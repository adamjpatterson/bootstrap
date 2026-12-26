"""TCP control panel using the same Host entry point and worker boundary as the CLI."""
import hashlib
import ipaddress
import sys
from html import escape
import json
import os
import secrets
import socket
import threading
import time
import tomllib
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, unquote

from rdflib import Literal, URIRef
from rdflib.namespace import RDFS

from .cli import absolute, atomic_write, instance_lock, main, validate_configuration, require_graph_execution, prepare_inputs, reject_pending_migration, instruction_text
from .configuration import FIELDS, preview
from .defaults import runtime_text
from .executor import Executor
from .interaction import Interaction
from .viewer import render
from .worker import parse_graph


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def graph_error_page(error):
    if 'Legacy instance:' in str(error):
        explanation = ('This instance uses an older state format. To try the current workflow, '
                       'select a parent folder in the directory tree and choose New instance, '
                       'then review Configuration and initialize it. '
                       'Reusing this older instance requires the explicit CLI migration command.')
    else:
        explanation = ('The graph could not be loaded. Check this instance’s inputs and '
                       'Configuration, or open a new directory and initialize an instance.')
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<title>Graph unavailable</title><style>body{font:16px/1.6 system-ui;'
            'color:#203047;padding:28px;max-width:720px}h1{font-size:22px}'
            'details{margin-top:24px}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>'
            '<h1>Graph unavailable</h1><p>'+escape(explanation)+'</p>'
            '<p>The saved graph has not been changed.</p>'
            '<details><summary>Technical details</summary><pre>'+escape(str(error))+
            '</pre></details></html>')


class Panel:
    def __init__(self, home, local, browse_root=None, worker_user=None):
        self.changes = threading.Condition()
        self.version = 0
        self.running = False
        self.lock = threading.RLock()
        self.local = local
        if worker_user is not None and local:
            raise ValueError("A worker account default requires separate-user execution, not --local")
        self.default_runtime_text = runtime_text(worker_user)
        self.browse_root_explicit = browse_root is not None
        self.browse_root = absolute(browse_root if browse_root is not None else Path.cwd()).resolve(strict=True)
        if not self.browse_root.is_dir():
            raise ValueError("Browse root must be a directory")
        self.home = absolute(home) if home is not None else None
        self.homes = {str(self.home)} if self.home is not None else set()
        self.channels = {}
        self.thread = None
        self.channel = Interaction(self.changed)
        if self.home is not None:
            self.channels[str(self.home)] = self.channel
        self.exit_code = None

    def changed(self):
        # Never acquire the panel lock here: notifications can originate inside
        # the interaction lock. Network writers run independently of the Host.
        with self.changes:
            self.version += 1
            self.changes.notify_all()

    def idle(self):
        if self.thread is not None and self.thread.is_alive():
            raise ValueError('Wait for the running instance to finish or pause first')

    def select(self, path):
        if not isinstance(path, str) or not path.strip():
            raise ValueError('Enter an instance directory')
        with self.lock:
            self.idle()
            target = absolute(path)
            if (target.exists() or target.is_symlink()) and not target.is_dir():
                raise ValueError("Choose a usable directory")
            self.home = target
            self.homes.add(str(self.home))
            self.channel = self.channels.setdefault(str(self.home), Interaction(self.changed))
            self.exit_code = None
            self.changed()

    def require_home(self):
        if self.home is None:
            raise ValueError('Open or create an instance first')

    def directories(self, path=None):
        directory = absolute(path or self.browse_root).resolve(strict=True)
        if not directory.is_dir():
            raise ValueError('Choose a directory')
        entries = []
        with os.scandir(directory) as children:
            for child in children:
                try:
                    if child.is_dir():
                        entries.append({'name': child.name, 'path': str(directory/child.name)})
                except OSError:
                    continue
                if len(entries) > 1000:
                    break
        entries.sort(key=lambda item: item['name'].casefold())
        return {'path': str(directory), 'parent': str(directory.parent),
                'directories': entries[:1000], 'truncated': len(entries) > 1000}

    def create(self, parent, name):
        if not isinstance(parent, str) or not parent.strip():
            raise ValueError('Choose a parent directory')
        if not isinstance(name, str) or not name.strip() or name in ('.', '..') or '/' in name or '\\' in name or '\x00' in name:
            raise ValueError('Enter a single directory name')
        with self.lock:
            self.idle()
            directory = absolute(parent).resolve(strict=True)
            if not directory.is_dir():
                raise ValueError('Choose a parent directory')
            target = directory/name
            target.mkdir(mode=0o755)  # Never reuse or overwrite an existing path.
            self.select(str(target))

    def arguments(self, command):
        self.require_home()
        return [command, '--home', str(self.home), *(['--local'] if self.local else [])]

    def initialize(self, purpose=None, text=None, expected=None):
        self.require_home()
        with self.lock:
            self.idle()
            if text is not None:
                preview(text)
                require_graph_execution(tomllib.loads(text))
                self.home.mkdir(parents=True, exist_ok=True, mode=0o755)
                with instance_lock(self.home):
                    reject_pending_migration(self.home)
                    current = self.configuration()
                    if current['digest'] != expected:
                        raise ValueError('Configuration changed on disk; reload before initializing')
                    if current['exists'] and text != current['text']:
                        raise ValueError('Save configuration before initializing missing inputs; existing files are preserved')
                    if purpose and not current['purpose_available']:
                        raise ValueError('Starting purpose requires a new starting graph and no active state')
                    if purpose is not None and (not isinstance(purpose, str) or not purpose.strip()):
                        raise ValueError('Purpose must not be empty')
                    config = tomllib.loads(text)
                    executor = self.configured_executor(config)
                    if not current['exists'] and ((self.home/'runtime.toml').exists() or (self.home/'runtime.toml').is_symlink()):
                        raise ValueError('runtime.toml exists but is not a readable configuration file')
                    if not current['exists']:
                        atomic_write(self.home/'runtime.toml', text.encode('utf-8'))
                    prepare_inputs(self.home, executor, purpose=purpose,
                                   execution_protocol=config["execution_protocol"])
                self.changed()
                return
            args = self.arguments('init')
            if not (self.home/'runtime.toml').exists():
                default_worker = tomllib.loads(self.default_runtime_text).get('worker_user')
                if default_worker:
                    args += ['--worker-user', default_worker]
            if purpose:
                args += ['--purpose', purpose]
            code = main(args, interface=self.channel)
            if code:
                raise ValueError('Initialization failed; see Activity for details')

    def configuration(self):
        self.require_home()
        path = self.home/'runtime.toml'
        text = path.read_text(encoding='utf-8') if path.is_file() else ''
        draft = text if path.is_file() else self.default_runtime_text
        names = ['runtime.toml', 'system.ttl', 'initial-graph.ttl']
        if (self.home/'bootstrap.md').exists() or (self.home/'bootstrap.md').is_symlink():
            names.insert(1, 'bootstrap.md')
        legacy = (self.home/'instructions.md').is_file() and not (self.home/'system.ttl').exists()
        if legacy:
            names = ['runtime.toml', 'instructions.md', 'initial-graph.ttl']
        inventory = [{'name': name, 'status': 'existing' if (self.home/name).is_file()
                      else 'unusable' if (self.home/name).exists() or (self.home/name).is_symlink() else 'missing'} for name in names]
        active = (self.home/'state/current').exists() or (self.home/'state/current').is_symlink()
        ready = all(item['status'] == 'existing' or (item['name'] == 'initial-graph.ttl' and active) for item in inventory)
        result = {'text': text, 'draft_text': draft, 'digest': digest(text), 'exists': path.is_file(),
                  'fields': FIELDS, 'inventory': inventory, 'ready': ready,
                  'purpose_available': not active and not (self.home/'initial-graph.ttl').exists() and not (self.home/'initial-graph.ttl').is_symlink()}
        try:
            seed = (self.home/'initial-graph.ttl').stat()
            seed_stamp = (seed.st_dev, seed.st_ino, seed.st_size, seed.st_mtime_ns, seed.st_ctime_ns)
        except OSError:
            seed_stamp = None
        result['revision'] = digest(text + json.dumps(inventory) + str(active) + str(seed_stamp))
        try:
            result['values'] = preview(draft)['values']
            config = tomllib.loads(draft)
            try:
                require_graph_execution(config)
                if ready:
                    from .host_graph import validate_execution_instructions
                    validate_execution_instructions(instruction_text(self.home, None, None, prepare=False, execution_protocol=config['execution_protocol']), config['execution_protocol'])
            except ValueError as error:
                result['ready'] = False
                result['execution_error'] = str(error)
            if 'reflection_roles' in config:
                result['compatibility_note'] = 'reflection_roles is retained for compatibility and has no effect on graph execution.'
        except (ValueError, TypeError, AttributeError) as error:
            result['values'] = None
            result['ready'] = False
            result['form_error'] = str(error)
        return result

    def starting_purpose(self, config_text):
        """Read the seed's purpose without substituting the model's current goal."""
        seed = self.home/'initial-graph.ttl'
        if not seed.is_file():
            return None
        try:
            executor = self.configured_executor(tomllib.loads(config_text))
            # Prepared inputs belong to the Operator, as in initialize_state.
            source = executor.call('read_graph_input',
                                   graph_text=seed.read_text(encoding='utf-8'),
                                   base_iri=seed.absolute().as_uri())
            graph = parse_graph(source['graph'], base=source.get('base_iri'))
            purposes = list(graph.objects(URIRef('urn:bootstrap:Purpose'), RDFS.comment))
        except (OSError, ValueError, TypeError, RuntimeError, SyntaxError):
            return None  # Metadata must not prevent configuration repair.
        if len(purposes) == 1 and isinstance(purposes[0], Literal) and str(purposes[0]).strip():
            return str(purposes[0])
        return None

    def save_configuration(self, text, expected):
        self.require_home()
        if not isinstance(text, str):
            raise ValueError('Configuration must be TOML text')
        config = tomllib.loads(text)
        validate_configuration(config)
        with self.lock:
            self.idle()
            if not self.home.is_dir():
                raise ValueError('Initialize the instance first')
            with instance_lock(self.home):
                if self.configuration()['digest'] != expected:
                    raise ValueError('Configuration changed on disk; reload it before saving')
                atomic_write(self.home/'runtime.toml', text.encode('utf-8'))

    def settings(self):
        text = self.configuration()['text']
        return tomllib.loads(text) if text else {}

    def configured_executor(self, config):
        return Executor(self.home/config.get('workspace', 'work'), self.home/'state',
                        config.get('worker_user'), self.local, config.get('tool_timeout', 60),
                        config.get('output_limit', 32000), max_revisions=config.get('max_revisions', 0))

    def executor(self):
        return self.configured_executor(self.settings())

    def state(self):
        self.require_home()
        # Current state is always read by the configured worker, including root deployments.
        if not self.home.is_dir():
            raise ValueError('Initialize or open an instance first')
        state = self.executor().call('read_state_optional')
        if state is not None:
            return state
        seed = self.home/'initial-graph.ttl'
        return {'revision': 'starting graph', 'graph': seed.read_text(encoding='utf-8'),
                'base_iri': seed.as_uri()}

    def records(self):
        from .records import list_records
        self.require_home()
        directory = self.home/self.settings().get('log_dir', 'records')
        records = list_records(directory, self.home, limit=30)
        policy = {'graph':'graph_exchange_v1','turtle_transcript':'turtle_transcript_v1'}.get(self.settings().get('execution_protocol'))
        for record in records:
            if record.get('execution_policy') != policy or policy is None:
                record['resumable'] = False
        return records

    def saved_events(self, record):
        with self.lock:
            if record not in [item['path'] for item in self.records()]:
                raise ValueError('Select an invocation from this instance')
            with (Path(record)/'events.jsonl').open('rb') as stream:
                stream.seek(0, 2)
                size = stream.tell()
                stream.seek(max(0, size - 2_000_000))
                if stream.tell():
                    stream.readline()  # Skip the partial first line.
                lines = stream.read().splitlines()
            events = []
            for line in lines[-500:]:
                try:
                    events.append(json.loads(line))
                except (UnicodeError, ValueError):
                    pass  # A running journal may have an incomplete final line.
            return events

    def start(self, resume=None):
        with self.lock:
            self.idle()
            require_graph_execution(self.settings())
            if resume and resume not in [r['path'] for r in self.records() if r['resumable']]:
                raise ValueError('Select a paused invocation from this instance')
            args = self.arguments('run')
            if resume:
                args += ['--resume', resume]
            channel = self.channel
            channel.stopping.clear()
            channel.result = None
            self.exit_code = None
            self.running = True
            self.changed()
            def execute():
                try:
                    self.exit_code = main(args, interface=channel)
                except Exception as error:
                    # Provider exception bodies can contain request data. Keep diagnostics safe.
                    channel.report('Host failed:', type(error).__name__)
                    self.exit_code = 1
                finally:
                    with self.lock:
                        self.running = False
                        self.changed()
            self.thread = threading.Thread(target=execute, name='bootstrap-host', daemon=True)
            self.thread.start()

    def snapshot(self, after=0):
        with self.lock:
            active = self.running
            snapshot = self.channel.snapshot(after)
            revision = None
            for event in reversed(self.channel.snapshot()['events']):
                if event['event'] in ('cycle_started', 'cycle_resumed', 'state_ready', 'cycle_finished', 'exchange_commit'):
                    revision = event.get('revision')
                    break
                if event['event'] == 'tool_result':
                    result = event.get('result', {}).get('result', {})
                    if isinstance(result, dict) and result.get('revision'):
                        revision = result['revision']
                        break
            configuration = self.configuration() if self.home is not None else {'revision': None, 'ready': False}
            return {**snapshot, 'configuration_revision': configuration['revision'],
                    'inputs_ready': configuration['ready'], 'home': str(self.home) if self.home is not None else None, 'homes': sorted(self.homes),
                    'active': active, 'exit_code': self.exit_code, 'revision': revision,
                    'local': self.local, 'browse_root': str(self.browse_root),
                    'browse_root_explicit': self.browse_root_explicit}


class PanelServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, panel, port=0, bind="127.0.0.1"):
        address = ipaddress.ip_address(bind)
        self.address_family = socket.AF_INET6 if address.version == 6 else socket.AF_INET
        self.loopback = address.is_loopback
        self.bind = str(address)
        self.panel = panel
        self.closed = threading.Event()
        self.heartbeat_interval = 15
        self.stream_slots = threading.BoundedSemaphore(16)
        self.stream_epoch = secrets.token_hex(8)
        self.token = secrets.token_urlsafe(32)
        super().__init__((self.bind, port), Handler)
        display = '::1' if address.version == 6 else '127.0.0.1'
        display = display if address.is_unspecified else self.bind
        authority = f'[{display}]' if address.version == 6 else display
        self.origin = f'http://{authority}:{self.server_port}'
        self.prefix = '/' + self.token + '/'

    def shutdown(self):
        self.closed.set()
        with self.panel.changes:
            self.panel.changes.notify_all()
        super().shutdown()

    def server_close(self):
        self.closed.set()
        with self.panel.changes:
            self.panel.changes.notify_all()
        super().server_close()

    @property
    def url(self):
        return self.origin + self.prefix


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Requests contain the local capability URL.

    def send(self, data, content_type='application/json; charset=utf-8', status=200):
        if not isinstance(data, (str, bytes)):
            data = json.dumps(data, ensure_ascii=True)
        content = data.encode('utf-8') if isinstance(data, str) else data
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'self'; object-src 'none'; base-uri 'none'")
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def route(self):
        server = self.server
        authority = self.headers.get('Host', '')
        parsed = urlsplit('http://' + authority)
        if (not parsed.hostname or parsed.username is not None or parsed.password is not None
                or parsed.path or parsed.query or parsed.fragment or any(c.isspace() for c in authority)):
            raise ValueError('Unexpected Host header')
        parsed.port  # Reject malformed port syntax.
        if server.loopback and authority != urlsplit(server.origin).netloc:
            raise ValueError('Unexpected Host header')
        origin = self.headers.get('Origin')
        if origin is not None and origin not in ('http://' + authority, 'https://' + authority):
            raise ValueError('Unexpected Origin header')
        path = urlsplit(self.path)
        if not path.path.startswith(server.prefix):
            raise ValueError('Open the control panel URL printed by the Host')
        return path.path[len(server.prefix):], parse_qs(path.query)

    def stream(self):
        server = self.server
        if not server.stream_slots.acquire(blocking=False):
            self.send({'error': 'Too many event connections'}, status=503)
            return
        try:
            self.connection.settimeout(5)
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Connection', 'close')
            self.end_headers()
            observed = -1
            while not server.closed.is_set():
                with server.panel.changes:
                    server.panel.changes.wait_for(
                        lambda: server.closed.is_set() or server.panel.version != observed,
                        timeout=server.heartbeat_interval)
                    version = server.panel.version
                if server.closed.is_set():
                    break
                if version != observed:
                    # Every frame is a bounded, replaceable snapshot. Reconnects
                    # recover retained state even when Last-Event-ID is too old.
                    value = server.panel.snapshot()
                    payload = json.dumps(value, ensure_ascii=True)
                    frame = f'id: {server.stream_epoch}:{version}\nevent: snapshot\ndata: {payload}\n\n'
                    observed = version
                else:
                    frame = ': heartbeat\n\n'
                self.wfile.write(frame.encode('utf-8'))
                self.wfile.flush()
        except (OSError, socket.timeout):
            pass  # A disconnected/slow viewer must not affect execution.
        finally:
            self.close_connection = True
            server.stream_slots.release()

    def check_instance(self):
        expected = self.headers.get('X-Bootstrap-Instance')
        if expected is not None and unquote(expected, errors='strict') != str(self.server.panel.home):
            raise ValueError('The selected instance changed; reload its state before continuing')

    def do_GET(self):
        try:
            route, query = self.route()
            if route in ('', 'app.js', 'activity-table.js', 'config-editor.js', 'directory-tree.js', 'style.css'):
                name = {'': 'index.html'}.get(route, route)
                content_type = {'index.html': 'text/html', 'app.js': 'text/javascript', 'activity-table.js': 'text/javascript', 'config-editor.js': 'text/javascript', 'directory-tree.js': 'text/javascript', 'style.css': 'text/css'}[name]
                self.send(files('bootstrap_graph').joinpath('web_assets', name).read_bytes(), content_type+'; charset=utf-8')
            elif route == 'api/stream':
                self.stream()
            elif route == 'api/directories':
                self.send(self.server.panel.directories(query.get('path', [None])[0]))
            elif route == 'api/status':
                self.send(self.server.panel.snapshot(int(query.get('after', ['0'])[0])))
            elif route == 'api/config':
                with self.server.panel.lock:
                    self.check_instance()
                    configuration = self.server.panel.configuration()
                    configuration['starting_purpose'] = self.server.panel.starting_purpose(configuration['draft_text'])
                    self.send(configuration)
            elif route == 'api/state':
                with self.server.panel.lock:
                    self.check_instance()
                    self.send(self.server.panel.state())
            elif route == 'api/records':
                with self.server.panel.lock:
                    self.check_instance()
                    self.send(self.server.panel.records())
            elif route == 'api/events':
                with self.server.panel.lock:
                    self.check_instance()
                    self.send(self.server.panel.saved_events(query.get('record', [''])[0]))
            elif route == 'api/graph':
                try:
                    with self.server.panel.lock:
                        expected = query.get('home', [None])[0]
                        if expected is not None and expected != str(self.server.panel.home):
                            raise ValueError('The selected instance changed; refresh the graph')
                        state = self.server.panel.state()
                    html = render(state['graph'], 'Process graph', state.get('base_iri'), revision=state['revision'])
                except (ValueError, TypeError, OSError, RuntimeError, SyntaxError) as error:
                    self.send(graph_error_page(error), 'text/html; charset=utf-8', status=400)
                    return
                self.send(html, 'text/html; charset=utf-8')
            else:
                self.send({'error': 'Not found'}, status=404)
        except (ValueError, TypeError, OSError, RuntimeError, SyntaxError) as error:
            self.send({'error': str(error)}, status=400)

    def do_POST(self):
        try:
            route, _ = self.route()
            if self.headers.get('X-Bootstrap-Token') != self.server.token:
                raise ValueError('Missing control panel token')
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 1048576:
                raise ValueError('Request must contain at most 1 MB of JSON')
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError('Request must be a JSON object')
            panel = self.server.panel
            # Serialize mutations and selection so a request cannot cross instances.
            with panel.lock:
                if route not in ('api/select', 'api/create'):
                    self.check_instance()
                if route == 'api/select':
                    panel.select(data.get('home'))
                elif route == 'api/create':
                    panel.create(data.get('parent'), data.get('name'))
                elif route == 'api/init':
                    panel.initialize(data.get('purpose'), data.get('text'), data.get('digest'))
                elif route == 'api/config/preview':
                    self.send(preview(data.get('text'), data.get('values')))
                    return
                elif route == 'api/config':
                    panel.save_configuration(data.get('text'), data.get('digest'))
                    panel.changed()
                    self.send({'ok': True, 'digest': digest(data['text'])})
                    return
                elif route == 'api/start':
                    panel.start(data.get('resume'))
                elif route == 'api/stop':
                    panel.require_home()
                    panel.channel.stop()
                elif route == 'api/message':
                    panel.require_home()
                    message = panel.channel.enqueue(data.get('text'), data.get('reply_to'))
                    self.send({'ok': True, 'message': message})
                    return
                elif route == 'api/answer':
                    panel.require_home()
                    panel.channel.answer(data.get('id'), data.get('text'))
                elif route == 'api/typing':
                    panel.require_home()
                    panel.channel.answer(data.get('id'), typing=True)
                else:
                    self.send({'error': 'Not found'}, status=404)
                    return
            panel.changed()
            self.send({'ok': True})
        except (ValueError, TypeError, OSError, RuntimeError, SyntaxError) as error:
            self.send({'error': str(error)}, status=400)


def serve(home=None, local=False, port=0, open_browser=False, bind="127.0.0.1", browse_root=None, json_output=False, worker_user=None):
    if not 0 <= port <= 65535:
        raise ValueError('Port must be between 0 and 65535')
    panel = Panel(home, local, browse_root, worker_user)
    with PanelServer(panel, port, bind) as server:
        address = f'[{bind}]' if ':' in bind else bind
        if json_output:
            print(json.dumps({'event': 'server_started', 'url': server.url,
                              'api_url': server.url + 'api/', 'token': server.token,
                              'bind': bind, 'port': server.server_port}), flush=True)
        else:
            print(f'Listening on {address}:{server.server_port}', flush=True)
            print(f'Control panel: {server.url}', flush=True)
        if not json_output and ipaddress.ip_address(bind).is_unspecified:
            print('For remote or container access, replace the URL host and port with the published address; keep its path.', flush=True)
        if open_browser:
            webbrowser.open(server.url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            panel.channel.stop()
            if panel.thread is not None and panel.thread.is_alive():
                print('Waiting for the current request and tools to finish…', file=sys.stderr, flush=True)
                panel.thread.join()
    return 0
