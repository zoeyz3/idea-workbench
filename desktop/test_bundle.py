"""Offline smoke test against an installed bundle. No GUI, personal data or keychain access."""
import os
from pathlib import Path
import sys
import subprocess
import shlex
import json
from tempfile import TemporaryDirectory


def verify(exe):
    exe = exe.resolve()
    with TemporaryDirectory() as home:
        env=dict(os.environ,HOME=home,LOCALAPPDATA=home,USERPROFILE=home)
        def run(*args,error=False,data=None):
            result=subprocess.run([str(exe),"--json",*args],input=data,capture_output=True,encoding="utf-8",env=env,timeout=15)
            assert result.returncode==(1 if error else 0),result.stderr
            return json.loads(result.stderr if error else result.stdout)
        with subprocess.Popen([str(exe),"--desktop-pipe"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,encoding="utf-8",env=env) as rpc:
            def call(op,**kw):
                rpc.stdin.write(json.dumps(dict(op=op,args=dict(account="default",**kw)))+"\n")
                rpc.stdin.flush()
                data=json.loads(rpc.stdout.readline())
                assert "value" in data,data.get("error")
                return data["value"]
            try:
                boot=call("boot")
                assert not boot["projects"] and boot["profile"]["mode"]=="agent"
                cli=boot["profile"]["cli"]
                if sys.platform == "win32":
                    assert cli=="& '"+str(exe).replace("'","''")+"'"
                    assert run("agent")["offline"][0]==cli+" --account default --json demo"
                    example=[str(exe),"--account","default","--json","demo"]
                else:
                    command=shlex.split(cli.replace('"$HOME"',shlex.quote(home)))
                    assert len(command)==1 and Path(command[0]).samefile(exe)
                    example=shlex.split(run("agent")["offline"][0].replace('"$HOME"',shlex.quote(home)))
                    assert example==command+["--account","default","--json","demo"]
                assert json.loads(subprocess.check_output(example,env=env,timeout=15))["data"]["sample"]
                assert "keys" not in run("account","status")
                assert "Agent" in run("search","test",error=True)["error"]
                assert call("configure",name="default",mode="api",model="test")
                assert run("account","status")["mode"]=="api"
                assert call("tick")["mode"]=="api"
                assert run("account","mode","agent")["mode"]=="agent"
                assert call("tick")["mode"]=="agent"
                start=call("agent_start")
                assert run("agent","check",start["code"])["ok"]
                assert call("agent_status")["state"]=="ok"
                run("agent","check",start["code"],error=True)
                assert not run("list")
                batch=run("agent")["import_format"]
                batch["cards"][0]["sources"][0]["url"]="https://www.reddit.com/r/example/comments/123"
                group=run("agent","import",data=json.dumps(batch))
                assert len(call("get",id=group["id"])["sources"])==1
                card=run("demo","--save")
                r=run("board","试验草稿","--from",card["id"],"--card","1")
                uid=r["id"]
                assert len(call("get",id=uid)["sources"])==3
                v=run("edit",uid,"--version","1","--section","counter","--text","评论并不代表购买。")
                assert v["data"]["versions"][-1]["v"]==2
                p=call("snapshot")["projects"][0]
                assert p["board"][2]["text"]=="评论并不代表购买。"
                p["text"]="桌面上补写的创作笔记"
                assert call("save",projects=[p])[uid]==3
                run("edit",uid,"--version","2","--note","旧版本覆盖",error=True)
                current=run("show",uid,"--sources")
                assert current["data"]["versions"][-1]["desktop"]["text"]==p["text"]
                assert len(current["sources"])==3
                assert len(run("show",uid,"--version","1")["data"]["versions"])==1
                run("account","add","other")
                assert not run("list")
                assert call("tick")["switched"]
                run("account","use","default")
                assert call("boot")["projects"][0]["text"]==p["text"]
                if sys.platform == "darwin" and os.environ.get("IDEA_TEST_LOCAL_FILES") == "1":
                    # Explicit opt-in only for builds verified to exclude the legacy backend.
                    home_path=Path(home).resolve()
                    folder=Path(call("profile")["directory"]).resolve()
                    assert folder.is_relative_to(home_path)
                    result=call("setup_services",provider="deepseek",model="offline-test",
                                monidKey="SYNTHETIC_search",modelKey="SYNTHETIC_model",auto=False)
                    assert result["enabled"] and "SYNTHETIC_" not in str(result)
                    assert run("account","status","--check-keys")["keys"]=={"monid":True,"model":True}
                    for kind in ("monid","model"):
                        keyfile=folder/"credentials"/(kind+".key")
                        assert keyfile.stat().st_mode & 0o777 == 0o600
                    run("account","forget","model","--yes")
                    assert not call("tick")["enabled"]
                    assert call("boot")["profile"]["needsKeys"]
                    run("account","key","model","--stdin",data="SYNTHETIC_rotated\n")
                    assert call("tick")["enabled"]
                    assert (folder/"credentials"/"model.key").read_text()=="SYNTHETIC_rotated"
                    assert "SYNTHETIC_" not in str(call("snapshot"))
                    print("PASS: isolated desktop and CLI share local files, rotation, removal, permissions")
                print("PASS: modes, agent import, receipt, replay, cards, sources, CLI-to-desktop, desktop-to-CLI, conflict, history, account separation")
            finally:
                rpc.stdin.close()


if __name__=="__main__":
    verify(Path(sys.argv[1]) if len(sys.argv)>1 else Path.home()/".local/bin/idea")
