import http.client
import json
import threading
import unittest
from unittest.mock import patch
import workbench as w


class Adapters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools={t["id"]:t for t in w.catalog()}

    def run_tool(self, name, **updates):
        payload={"tool":name,"values":{f["key"]:f["default"] for f in self.tools[name]["fields"]}}
        payload["values"].update(updates)
        return w.execute(payload)

    def test_csv_profile(self):
        result=self.run_tool("csv")
        self.assertEqual(result["exit_code"],0)
        self.assertIsInstance(json.loads(result["stdout"]),dict)

    def test_csv_schema(self):
        result=self.run_tool("csv",source="qty\nwrong\n",schema='{"columns":{"qty":{"type":"integer"}}}')
        self.assertEqual(result["exit_code"],1)

    def test_jsonl(self):
        result=self.run_tool("jsonl")
        self.assertEqual(result["exit_code"],1)
        self.assertIsInstance(json.loads(result["stdout"]),dict)

    def test_config(self):
        result=self.run_tool("config")
        self.assertEqual(result["exit_code"],1)
        self.assertIn("/debug",result["stdout"])

    def test_patch(self):
        result=self.run_tool("patch",max_lines="3")
        self.assertEqual(result["exit_code"],1)
        self.assertIn("+3 / -1",result["stdout"])

    def test_markdown(self):
        result=self.run_tool("markdown")
        self.assertEqual(result["exit_code"],1)
        self.assertEqual(len(json.loads(result["stdout"])["issues"]),2)

    def test_markdown_outside(self):
        result=self.run_tool("markdown",source="[outside](../private-file)",guide="")
        self.assertEqual(json.loads(result["stdout"])["issues"][0]["kind"],"outside_root")

    def test_rtl(self):
        result=self.run_tool("rtl")
        self.assertEqual(result["exit_code"],1)
        self.assertIn("RG001",result["stdout"])

    def test_persian(self):
        result=self.run_tool("persian",source="كتاب 23",digits="persian")
        self.assertEqual(result["exit_code"],0,result)
        self.assertIn("کتاب ۲۳",result["stdout"])

    def test_logs(self):
        result=self.run_tool("logs")
        self.assertEqual(result["exit_code"],0)
        self.assertEqual(result["artifact"]["name"],"redacted.log")
        self.assertIn("[TOKEN]",result["artifact"]["text"])

    def test_ics(self):
        result=self.run_tool("timetable",source="title,start,end\nMeeting,2027-01-11T09:00Z,2027-01-11T10:00Z\n")
        self.assertEqual(result["exit_code"],0)
        self.assertIn("BEGIN:VCALENDAR\r\n",result["artifact"]["text"])

    def test_ics_reject(self):
        result=self.run_tool("timetable",source="title,start,end\nA,2027-01-11T09:00Z,2027-01-11T10:00Z\nB,2027-01-11T09:30Z,2027-01-11T10:30Z\n",strict="reject")
        self.assertEqual(result["exit_code"],3)
        self.assertIsNone(result["artifact"])

    def test_chess(self):
        result=self.run_tool("chess",mode="cards")
        self.assertEqual(result["exit_code"],0,result)
        self.assertIn("recorded_answers",result["stdout"])

    def test_cards(self):
        result=self.run_tool("cards")
        self.assertEqual(result["exit_code"],0,result)
        self.assertEqual(result["artifact"]["name"],"deck.json")
        self.assertIn("Total:",result["stdout"])

    def test_reject_unknown_and_injection(self):
        for name,values in [("shell",{}),("config",{"before_type":"--foo"}),("patch",{"max_lines":"$(whoami)"})]:
            with self.subTest(name=name),self.assertRaises(ValueError):
                if name in self.tools:
                    self.run_tool(name,**values)
                else:
                    w.execute({"tool":name,"values":values})

    def test_per_field_limit(self):
        with self.assertRaises(ValueError):
            self.run_tool("logs",source="x"*(w.MAX_FIELD+1))

    def test_output_limit(self):
        with patch.object(w,"MAX_STREAM",20),self.assertRaises(ValueError):
            self.run_tool("csv")

    def test_timeout(self):
        with patch.object(w,"RUN_TIMEOUT",.001),self.assertRaises(ValueError):
            self.run_tool("csv")


class HTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=w.Server(("127.0.0.1",0))
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request(self,method,path,body=None,headers=None):
        conn=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            conn.request(method,path,body=body,headers=headers or {})
            response=conn.getresponse()
            return response.status,response.read(),dict(response.getheaders())
        finally:
            conn.close()

    def authorized(self):
        return {"Content-Type":"application/json","Origin":self.server.origin,"X-Workbench-CSRF":self.server.token}

    def test_catalog(self):
        status,body,headers=self.request("GET","/api/catalog")
        self.assertEqual(status,200)
        self.assertEqual(len(json.loads(body)["tools"]),11)
        self.assertIn("default-src 'none'",headers["Content-Security-Policy"])
        self.assertEqual(headers["Cache-Control"],"no-store")

    def test_static(self):
        for path in ("/","/app.css","/app.js"):
            self.assertEqual(self.request("GET",path)[0],200)

    def test_no_arbitrary_file(self):
        self.assertEqual(self.request("GET","/workbench.py")[0],404)
        self.assertEqual(self.request("GET","/../WORKBENCH.md")[0],404)

    def test_host(self):
        self.assertEqual(self.request("GET","/api/catalog",headers={"Host":"attacker.invalid"})[0],403)

    def test_origin_csrf(self):
        for updates in ({"Origin":"https://attacker.invalid"},{"X-Workbench-CSRF":"bad"}):
            self.assertEqual(self.request("POST","/api/run","{}",{**self.authorized(),**updates})[0],403)

    def test_non_ascii_token(self):
        headers=self.authorized()
        headers["X-Workbench-CSRF"]="é"
        self.assertEqual(self.request("POST","/api/run","{}",headers)[0],403)

    def test_requires_origin(self):
        headers=self.authorized()
        headers.pop("Origin")
        self.assertEqual(self.request("POST","/api/run","{}",headers)[0],403)

    def test_content_type(self):
        self.assertEqual(self.request("POST","/api/run","{}",{**self.authorized(),"Content-Type":"text/plain"})[0],415)

    def test_limit(self):
        self.assertEqual(self.request("POST","/api/run","{}",{**self.authorized(),"Content-Length":str(w.MAX_REQUEST+1)})[0],413)

    def test_actual_http_run(self):
        body=json.dumps({"tool":"logs","values":{"source":"email test@example.invalid"}})
        status,result,_=self.request("POST","/api/run",body,self.authorized())
        self.assertEqual(status,200,result)
        self.assertIn("[EMAIL]",json.loads(result)["artifact"]["text"])

    def test_loopback_only(self):
        with self.assertRaises(ValueError):
            w.Server(("0.0.0.0",0))


if __name__=="__main__":
    unittest.main()
