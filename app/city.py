"""Small IPC client, also usable without the MCP SDK."""
import json, os, re, sys, time, uuid
from pathlib import Path

ROOT = Path(os.environ['LOCALAPPDATA']) / 'RockCityBridge'

def session():
    path = ROOT / 'session'
    if not path.is_file():
        raise RuntimeError("No city session. Load a city with Rock City Bridge enabled.")
    return path.read_text(encoding="utf-8-sig").strip()

def request(command, *args, expected=None):
    sid = session()
    if expected is not None and expected != sid:
        raise RuntimeError("Session changed. Inspect city again.")
    read_only = command in ("state","landscape","repairs","roads","blocks","utilities","survey","footprints","services","sites","lines","busstops","roadinfo","savestatus","roadtypes","waste","shore") or (command in ("tiles","budgets") and not args)
    if command=="summary" and not args:read_only=True
    if not read_only and not expected:
        raise ValueError("Use session from city_state before writing")
    parts = [command, *map(str, args)]
    width=100 if command=="zones" else 80
    if not all(re.fullmatch(r"[a-z0-9.,-]{1,%d}"%width, s) for s in parts) or len("|".join(parts))>1950:
        raise ValueError("Invalid parameter")
    key = uuid.uuid4().hex
    tmp, req, out = [ROOT / (key+ext) for ext in (".part", ".req", ".json")]
    start = time.perf_counter()
    deadline = 621355968000000000 + time.time_ns()//100 + 50000000
    tmp.write_text("|".join([sid, str(deadline), *parts]), encoding="ascii")
    tmp.rename(req)
    while time.perf_counter()-start < 6:
        if out.exists():
            try:
                result = json.loads(out.read_text(encoding="utf-8-sig"))
                out.unlink()
            except PermissionError:
                time.sleep(.02)
                continue
            if 'error' in result:
                raise RuntimeError(result['error'])
            result['elapsed_ms'] = round((time.perf_counter()-start)*1000, 1)
            result['session'] = sid
            return result
        time.sleep(.005)
    req.unlink(missing_ok=True)
    raise TimeoutError(f"Game not responding. Inspect state before retry. Request {key}")

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    import background
    actions={"saveas":background.save_as,"overview":background.overview,"advance":background.advance}
    command=sys.argv[1] if len(sys.argv)>1 else "state"
    sid=os.getenv("ROCK_SESSION")
    args=sys.argv[2:]
    if command in actions:
        if command!="overview" and not sid:
            raise ValueError("Set ROCK_SESSION to the inspected city session")
        if command=="advance":
            args=[float(args[0]),int(args[1]) if len(args)>1 else 1]
        result=actions[command](sid or session(),*args)
    else:
        result=request(command,*args,expected=sid)
    print(json.dumps(result,ensure_ascii=False))
