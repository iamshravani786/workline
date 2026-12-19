"""Optional mock systems. python3 mock_tools.py -> http://localhost:9000  (stdlib only)
POST /email {"to","subject","body"} | POST /po {"vendor","amount","approved_by"} | POST /notify {"to","text"}
Everything is only written to tools_log.jsonl. Nothing leaves the laptop."""
import json,os,time
from http.server import BaseHTTPRequestHandler,HTTPServer
LOG=os.path.join(os.path.dirname(os.path.abspath(__file__)),"tools_log.jsonl")
class H(BaseHTTPRequestHandler):
    def do_POST(self):
        n=int(self.headers.get("Content-Length",0)); body=json.loads(self.rfile.read(n) or b"{}"); tool=self.path.strip("/")
        if tool=="po" and not body.get("approved_by"):
            self.send_response(400); self.end_headers(); self.wfile.write(b'{"error":"PO needs a named human approver"}'); return
        open(LOG,"a").write(json.dumps({"ts":time.strftime("%Y-%m-%dT%H:%M:%S"),"tool":tool,**body})+"\n")
        self.send_response(200); self.send_header("Content-Type","application/json"); self.end_headers(); self.wfile.write(b'{"ok":true}')
    def log_message(self,*a): pass
if __name__=="__main__": HTTPServer(("0.0.0.0",9000),H).serve_forever()
