"""Bounded MCP client for the known read-only dm endpoint; no credentials."""
import json
import urllib.request
import time

URL = 'https://mcp.dm.de/mcp'
LIMIT = 2 * 1024 * 1024
TOOLS = {'searchProducts','getProductDetails','findNearbyStores','getStoreAvailability','renderProductTiles'}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

class Client:
    def __init__(self):
        self.opener = urllib.request.build_opener(NoRedirect())
        self.session = None
        self.counter = 0
        self.version = '2025-06-18'

    def request(self, method, params=None, notify=False):
        self.counter += 1
        body = {'jsonrpc':'2.0','method':method}
        if params is not None: body['params'] = params
        if not notify: body['id'] = self.counter
        headers = {'Accept':'application/json, text/event-stream','Content-Type':'application/json','User-Agent':'DODENA Home Inventory/0.1.15'}
        if method != 'initialize': headers['MCP-Protocol-Version'] = self.version
        if self.session: headers['MCP-Session-Id'] = self.session
        req = urllib.request.Request(URL, json.dumps(body).encode(), headers, method='POST')
        with self.opener.open(req, timeout=12) as res:
            self.session = res.headers.get('Mcp-Session-Id', self.session)
            if notify: return None
            deadline = time.monotonic() + 15
            if 'text/event-stream' in res.headers.get('Content-Type',''):
                total = 0; parts = []
                while True:
                    if time.monotonic() > deadline: raise ValueError('MCP-Zeitlimit überschritten.')
                    line = res.readline(LIMIT+1)
                    total += len(line)
                    if total > LIMIT: raise ValueError('dm-Antwort zu groß.')
                    if not line: raise ValueError('MCP-Antwort fehlt.')
                    line = line.decode().rstrip('\r\n')
                    if line.startswith('data:'): parts.append(line[5:].lstrip())
                    elif not line and parts:
                        msg = json.loads('\n'.join(parts)); parts.clear()
                        if isinstance(msg,dict) and msg.get('id') == self.counter: break
            else:
                raw = res.read(LIMIT+1)
                if len(raw)>LIMIT: raise ValueError('dm-Antwort zu groß.')
                msg = json.loads(raw)
            if not isinstance(msg,dict) or msg.get('jsonrpc') != '2.0' or msg.get('id') != self.counter or 'error' in msg or not isinstance(msg.get('result'),dict):
                raise ValueError('Ungültige MCP-Antwort.')
            return msg['result']

    def connect(self):
        result = self.request('initialize', {'protocolVersion':self.version,'capabilities':{},'clientInfo':{'name':'DODENA Home Inventory','version':'0.1.15'}})
        if result.get('protocolVersion') != self.version: raise ValueError('MCP-Protokoll nicht unterstützt.')
        self.request('notifications/initialized',notify=True)

    def call(self, name, args):
        if name not in TOOLS: raise ValueError('Nicht erlaubte dm-Funktion.')
        result = self.request('tools/call', {'name':name,'arguments':args})
        if result.get('isError'): raise ValueError('dm meldet einen Fehler.')
        return result
