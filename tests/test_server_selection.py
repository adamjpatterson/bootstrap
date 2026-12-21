"""TCP launch and directory selection contracts, without model API calls."""
import io
import http.client
import socket
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from bootstrap_graph.cli import main
from bootstrap_graph.web import Panel, PanelServer, serve


class ServerSelectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.panel = Panel(None, local=True)
        self.server = PanelServer(self.panel)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def request(self, path, data=None, headers=None):
        content = json.dumps(data).encode() if data is not None else None
        hdr = {'X-Bootstrap-Token': self.server.token, **(headers or {})}
        with urlopen(Request(self.server.url + path, content, hdr), timeout=5) as response:
            return json.loads(response.read())

    def test_unselected_startup_does_not_write_or_choose_an_instance(self):
        snapshot = self.request('api/status')
        self.assertIsNone(snapshot['home'])
        self.assertEqual(snapshot['homes'], [])
        self.assertFalse(snapshot['inputs_ready'])
        self.assertEqual(list(self.root.iterdir()), [])
        for path, data in [('api/config', None), ('api/records', None),
                           ('api/init', {}), ('api/start', {}),
                           ('api/message', {'text': 'hello'})]:
            with self.subTest(path=path), self.assertRaises(HTTPError) as error:
                self.request(path, data)
            self.assertEqual(error.exception.code, 400)
            error.exception.close()

    def test_directory_listing_includes_only_folders_and_handles_unicode(self):
        (self.root / 'z-folder').mkdir()
        (self.root / 'á-folder').mkdir()
        (self.root / 'not-a-folder.txt').write_text('example')
        value = self.request('api/directories?path=' + quote(str(self.root)))
        self.assertEqual(value['path'], str(self.root))
        self.assertEqual(value['parent'], str(self.root.parent))
        self.assertEqual([item['name'] for item in value['directories']], ['z-folder', 'á-folder'])
        self.assertFalse(value['truncated'])
        with self.assertRaises(HTTPError) as error:
            self.request('api/directories?path=' + quote(str(self.root / 'missing')))
        error.exception.close()

    def test_new_directory_selects_without_initializing_inputs(self):
        self.request('api/create', {'parent': str(self.root), 'name': 'my inquiry'})
        home = self.root / 'my inquiry'
        self.assertEqual(self.panel.home, home)
        self.assertEqual(list(home.iterdir()), [])
        self.assertFalse(self.request('api/status')['inputs_ready'])
        self.assertFalse(self.request('api/config')['exists'])
        with self.assertRaises(HTTPError) as error:
            self.request('api/create', {'parent': str(self.root), 'name': 'my inquiry'})
        error.exception.close()
        self.assertEqual(list(home.iterdir()), [])

    def test_new_directory_rejects_traversal_and_preserves_selection(self):
        for name in ('', '.', '..', '../outside', '/absolute', 'nested/name', 'nested\\name'):
            with self.subTest(name=name), self.assertRaises(HTTPError) as error:
                self.request('api/create', {'parent': str(self.root), 'name': name})
            error.exception.close()
        self.assertIsNone(self.panel.home)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_creation_and_selection_are_blocked_while_running(self):
        release = threading.Event()
        self.panel.thread = threading.Thread(target=release.wait)
        self.panel.thread.start()
        try:
            for route, data in [('create', {'parent': str(self.root), 'name': 'blocked'}),
                                ('select', {'home': str(self.root)})]:
                with self.assertRaises(HTTPError) as error:
                    self.request('api/' + route, data)
                error.exception.close()
            self.assertEqual(list(self.root.iterdir()), [])
        finally:
            release.set()
            self.panel.thread.join(2)

    def test_existing_directory_is_preserved_and_file_is_rejected(self):
        marker = self.root / 'keep.txt'
        marker.write_text('keep')
        self.request('api/select', {'home': str(self.root)})
        self.assertEqual(marker.read_text(), 'keep')
        with self.assertRaises(HTTPError) as error:
            self.request('api/select', {'home': str(marker)})
        error.exception.close()
        self.assertEqual(self.panel.home, self.root)

    def test_wildcard_binding_accepts_published_authority_but_rejects_foreign_origin(self):
        with PanelServer(self.panel, bind='0.0.0.0') as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                self.assertEqual(server.server_address[0], '0.0.0.0')
                request = Request(server.url + 'api/status', headers={
                    'Host': 'container.example:8123', 'Origin': 'http://container.example:8123'})
                with urlopen(request, timeout=5) as response:
                    self.assertIsNone(json.loads(response.read())['home'])
                for origin in ('https://foreign.example', 'null'):
                    request = Request(server.url + 'api/status', headers={
                        'Host': 'container.example:8123', 'Origin': origin})
                    with self.assertRaises(HTTPError) as error:
                        urlopen(request, timeout=5)
                    error.exception.close()
                request = Request(server.url + 'api/create', data=b'{}', headers={
                    'Host': 'container.example:8123', 'Content-Type': 'application/json'})
                with self.assertRaises(HTTPError) as error:
                    urlopen(request, timeout=5)
                error.exception.close()
            finally:
                server.shutdown()
                thread.join(2)

    def test_loopback_binding_rejects_alternate_host_even_with_token(self):
        with self.assertRaises(HTTPError) as error:
            self.request('api/status', headers={'Host': 'foreign.example'})
        error.exception.close()

    def test_explicit_port_is_used_and_occupied_ports_fail(self):
        with PanelServer(self.panel) as temporary:
            port = temporary.server_port
        with PanelServer(self.panel, port=port) as fixed:
            self.assertEqual(fixed.server_port, port)
            with self.assertRaises(OSError):
                PanelServer(self.panel, port=port)

    def test_ipv6_loopback_url_and_request(self):
        if not socket.has_ipv6:
            self.skipTest('IPv6 unavailable')
        try:
            server = PanelServer(self.panel, bind='::1')
        except OSError:
            self.skipTest('IPv6 loopback unavailable')
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            self.assertTrue(server.url.startswith('http://[::1]:'))
            connection = http.client.HTTPConnection('::1', server.server_port, timeout=5)
            try:
                connection.request('GET', server.prefix + 'api/status')
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertIsNone(json.loads(response.read())['home'])
            finally:
                connection.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)

    def test_cli_defaults_and_explicit_launch_options(self):
        with patch('bootstrap_graph.web.serve', return_value=0) as launch:
            self.assertEqual(main(['--serve']), 0)
            self.assertIsNone(launch.call_args.args[0])
            self.assertFalse(launch.call_args.kwargs['open_browser'])
            self.assertEqual(launch.call_args.kwargs['bind'], '127.0.0.1')
            main(['--serve', '--open', '--bind', '0.0.0.0', '--port', '8080', '--home', str(self.root)])
            self.assertTrue(launch.call_args.kwargs['open_browser'])
            self.assertEqual(launch.call_args.kwargs['port'], 8080)
            self.assertEqual(launch.call_args.kwargs['bind'], '0.0.0.0')
        for args in (['init', '--open'], ['init', '--port', '0'], ['init', '--bind', '127.0.0.1'],
                     ['--serve', '--no-open'], ['--serve', '--headless']):
            with self.subTest(args=args), patch('sys.stderr', io.StringIO()), self.assertRaises(SystemExit):
                main(args)

    def test_browse_root_defaults_to_launch_directory_without_selecting_home(self):
        panel = Panel(None, local=True)
        self.assertEqual(panel.browse_root, Path.cwd().resolve())
        self.assertFalse(panel.snapshot()['browse_root_explicit'])
        self.assertIsNone(panel.snapshot()['home'])

    def test_explicit_browse_root_is_validated_and_does_not_restrict_navigation(self):
        folder = self.root/'folders'
        folder.mkdir()
        panel = Panel(None, local=True, browse_root=folder)
        self.assertEqual(panel.snapshot()['browse_root'], str(folder))
        self.assertTrue(panel.snapshot()['browse_root_explicit'])
        self.assertEqual(panel.directories()['path'], str(folder))
        self.assertEqual(panel.directories(str(self.root))['path'], str(self.root))
        self.assertIsNone(panel.home)
        for path in (self.root/'missing', self.root/'file.txt'):
            if path.name == 'file.txt':
                path.write_text('not a directory')
            with self.subTest(path=path), self.assertRaises((ValueError, OSError)):
                Panel(None, local=True, browse_root=path)

    def test_browse_root_cli_dispatch_and_tree_asset(self):
        with patch('bootstrap_graph.web.serve', return_value=0) as launch:
            self.assertEqual(main(['--serve', '--browse-root', str(self.root)]), 0)
            self.assertEqual(launch.call_args.kwargs['browse_root'], self.root)
        with patch('sys.stderr', io.StringIO()), self.assertRaises(SystemExit):
            main(['init', '--browse-root', str(self.root)])
        with urlopen(self.server.url+'directory-tree.js', timeout=5) as response:
            self.assertIn(b'class DirectoryTree', response.read())

    def test_invalid_bind_and_port_fail_before_serving(self):
        for port in (-1, 65536):
            with self.assertRaises(ValueError):
                serve(port=port)
        with self.assertRaises(ValueError):
            serve(bind='not-an-ip')

    def test_browser_opens_only_on_request(self):
        with patch.object(PanelServer, 'serve_forever', side_effect=KeyboardInterrupt), \
                patch('bootstrap_graph.web.webbrowser.open') as browser, patch('sys.stdout', io.StringIO()):
            serve()
            browser.assert_not_called()
            serve(open_browser=True)
            self.assertTrue(browser.call_args.args[0].startswith('http://127.0.0.1:'))
