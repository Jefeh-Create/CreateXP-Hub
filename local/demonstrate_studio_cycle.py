"""Run a labelled synthetic Studio lifecycle through the isolated HTTP API."""
from contextlib import closing
from datetime import datetime,timedelta,timezone
import http.client
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
from server import load_configs,make_server
from store import Store

ROOT=Path(__file__).resolve().parents[1]
def main(out):
    out=Path(out)
    if out.exists(): raise FileExistsError(out)
    out.mkdir(parents=True)
    temp=TemporaryDirectory(dir=out)
    dbpath=Path(temp.name)/"studio-lifecycle.sqlite3"
    configs=load_configs("createxp-hub")
    store=Store(dbpath,configs,True)
    server=make_server(0,store,"createxp-hub")
    Thread(target=server.serve_forever,daemon=True).start()
    port=server.server_address[1]
    transcript=[]
    def call(method,path,body=None,key=None):
        headers={"Origin":f"http://{server.server_address[0]}:{port}","X-MycoHub-Session":server.token}
        raw=None
        if body is not None:
            raw=json.dumps(body).encode()
            headers["Content-Type"]="application/json"
            headers["Content-Length"]=str(len(raw))
        if key: headers["Idempotency-Key"]=key
        with closing(http.client.HTTPConnection(server.server_address[0],port,timeout=4)) as c:
            c.request(method,path,body=raw,headers=headers)
            response=c.getresponse()
            data=json.loads(response.read() or b"null")
            transcript.append({"method":method,"path":path,"status":response.status,"response":data})
            if response.status not in (200,201): raise RuntimeError((method,path,response.status,data))
            return data
    try:
        base="/api/workspaces/mycoquest-undergrowth"
        report=call("GET","/api/health")
        if report["buildInfo"]["commit"] != os.popen(f'git -C "{ROOT}" rev-parse HEAD').read().strip(): raise RuntimeError("served candidate mismatch")
        directive=call("POST",base+"/correspondence",{"kind":"directive","agent":"claude","title":"SIMULATION · Restore the MycoQuest test grove","scope":"Demonstrate the isolated Studio lifecycle against disposable data only","body":"Synthetic cycle only. No live MycoQuest work or files. Record one checkpoint, one exact candidate, an independent Buffy QA fixture, and Director disposition as clearly simulated evidence.","source":"Director demonstration fixture · not an issued production directive","evidence":[]}, "cycle-dir-0001")
        did=directive["result"]
        call("POST",f"{base}/directives/{did}/approve",{"revision":1},"cycle-approve-01")
        dispatched=call("POST",f"{base}/directives/{did}/dispatch",{"revision":1,"method":"Simulated packet handoff to a disposable fixture agent","branch":"demo/mycoquest-cycle","startRevision":"fixture-base"},"cycle-dispatch-1")
        assignment=dispatched["result"]["assignment"]
        call("POST",f"{base}/directives/{did}/acknowledge",{"revision":1,"agent":"claude","branch":"demo/mycoquest-cycle","startRevision":"fixture-base","note":"SIMULATION: fixture acknowledgement"},"cycle-acknowledge")
        run=call("POST",base+"/studio/runs",{"taskId":assignment,"owner":"claude","runRef":"SIMULATION-run-001","branch":"demo/mycoquest-cycle","state":"running","evidence":"Synthetic API demonstration; no agent session launched."},"cycle-run-start")
        run_id=store.workspace("mycoquest-undergrowth")["hubWorkItems"][-1]["runs"][0]["id"]
        call("POST",base+"/studio/runs",{"taskId":assignment,"owner":"claude","expectedRun":run_id,"state":"finished","evidence":"SIMULATION: checkpoint and fixture candidate prepared","recordedBy":"claude"},"cycle-run-finish")
        call("POST",base+"/checkpoints",{"taskId":assignment,"owner":"claude","actor":"claude","branch":"demo/mycoquest-cycle","revision":"f"*40,"completed":"SIMULATION: synthetic checkpoint only","outstanding":"None in fixture","blocker":"","nextAction":"Register disposable engineering candidate","evidence":["fixture:cycle-001"]},"cycle-checkpoint")
        candidate_sha="e"*40
        registered=call("POST",base+"/candidates",{"id":"simulation-cycle-001","title":"SIMULATION · MycoQuest grove recovery","candidate":candidate_sha,"baseline":"d"*40,"author":"claude","reviewer":"buffy","source":"fixture:cycle-001","evidence":["fixture:cycle-001"],"scope":"Test records only","engineeringResult":"Synthetic change, no repository files changed","directiveId":did,"directiveRevision":1},"cycle-candidate")
        call("POST",base+"/tasks/simulation-cycle-001/records",{"candidate":candidate_sha,"revision":1,"kind":"qa","outcome":"pass","note":"SIMULATION QA by Buffy identity fixture. No human review was performed.","evidence":"fixture:qa-001","scope":"Lifecycle API checks only","results":"Disposable HTTP handlers passed","severity":"None in fixture","actions":"None"},"cycle-qa")
        call("POST",base+"/tasks/simulation-cycle-001/records",{"candidate":candidate_sha,"revision":2,"kind":"disposition","outcome":"accepted","note":"SIMULATION director disposition fixture. Jeffry did not approve this candidate."},"cycle-disposition")
        reopened=Store(dbpath,configs,True)
        data=reopened.workspace("mycoquest-undergrowth")
        item=next(x for x in data["hubWorkItems"] if x["id"]==assignment)
        if item["status"]!="accepted" or len(item["checkpoints"])!=1: raise RuntimeError("lifecycle assertion failed")
        health2=call("GET","/api/health")
        transcript.append({"persistenceAcrossStoreRestart":True,"assignment":assignment,"candidate":registered["result"].get("id"),
            "status":item["status"],"checkpoints":len(item["checkpoints"]),"candidateHistory":data["tasks"][-1]["history"],
            "decisions":data["decisions"]})
        with (out/"lifecycle-demo.json").open("x",encoding="utf-8") as f: json.dump({"fixtureOnly":True,"candidate":health2["buildInfo"]["commit"],"transcript":transcript},f,indent=2)
    finally:
        server.shutdown()
        server.server_close()
        temp.cleanup()

if __name__=="__main__":
    import sys
    main(sys.argv[1])
