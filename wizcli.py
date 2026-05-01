#!/usr/bin/env python3
import asyncio
import json
import re as _re
import socket

try:
    from pywizlight import wizlight, PilotBuilder
    HAS_PYWIZLIGHT = True
except ImportError:
    HAS_PYWIZLIGHT = False

# ── ANSI codes ────────────────────────────────────────────────────────────────
R   = "\033[0m"
B   = "\033[1m"
DIM = "\033[2m"
YL  = "\033[93m"
CY  = "\033[96m"
GR  = "\033[92m"
RD  = "\033[91m"
WH  = "\033[97m"

# ── WiZ UDP constants ─────────────────────────────────────────────────────────
PORT = 38899
DISCOVERY_MSG = json.dumps(
    {"method": "registration", "params": {"phoneIp": "1.2.3.4", "register": False}}
).encode()
OFF_MSG    = json.dumps({"method": "setPilot", "params": {"state": False}}).encode()
ON_MSG     = json.dumps({"method": "setPilot", "params": {"state": True}}).encode()
STATUS_MSG = json.dumps({"method": "getPilot",  "params": {}}).encode()

NAMED_COLORS = {
    "red":    (255,   0,   0),
    "green":  (  0, 255,   0),
    "blue":   (  0,   0, 255),
    "white":  (255, 255, 255),
    "warm":   (255, 180,  80),
    "yellow": (255, 220,   0),
    "purple": (160,   0, 255),
    "pink":   (255,   0, 180),
    "orange": (255, 100,   0),
    "cyan":   (  0, 220, 255),
}

_ANSI = _re.compile(r'\033\[[0-9;]*m')
def vlen(s): return len(_ANSI.sub("", s))


# ─────────────────────────────────────────────────────────────────────────────
# Banner
# ─────────────────────────────────────────────────────────────────────────────

def print_banner():
    W  = 54
    LW = 26
    RW = W - LW - 3
    GD = "\033[33m"

    def top():  return f"  {GD}╔{'═'*W}╗{R}"
    def bot():  return f"  {GD}╚{'═'*W}╝{R}"
    def hdiv(): return f"  {GD}╠{'═'*W}╣{R}"
    def sdiv(): return f"  {GD}╟{'─'*(LW+1)}┼{'─'*(RW+1)}╢{R}"
    def cmid(): return f"  {GD}╠{'═'*(LW+1)}╤{'═'*(RW+1)}╣{R}"

    def full(text, vis=None):
        pad = W - (vis if vis is not None else vlen(text)) - 1
        return f"  {GD}║{R} {text}{' '*pad}{GD}║{R}"

    def cols(left, right):
        lpad = LW - vlen(left)
        rpad = RW - vlen(right)
        return f"  {GD}║{R} {left}{' '*lpad}{GD}│{R} {right}{' '*rpad}{GD}║{R}"

    cmds = [
        (f"scan",                               "re-scan network for bulbs"),
        (f"on  {DIM}<#|all>{R}",                "turn on  bulb(s)"),
        (f"off {DIM}<#|all>{R}",                "turn off bulb(s)"),
        (f"dim {DIM}<#|all> <1-100>{R}",        "set brightness %"),
        (f"color {DIM}<#|all> <name|r,g,b>{R}", "set colour"),
        (f"temp  {DIM}<#|all> <2200-6500>{R}",  "colour temperature (K)"),
        (f"status {DIM}[#|all]{R}",             "refresh & show status"),
        (f"help",                               "show this panel again"),
        (f"quit",                               "exit"),
    ]

    color_list = list(NAMED_COLORS.keys())
    half  = (len(color_list) + 1) // 2
    pairs = list(zip(color_list[:half], color_list[half:] + [""]))

    lines = [
        top(),
        full(f"{B}{WH}💡  WiZ Bulb Manager{R}", vlen("💡  WiZ Bulb Manager") + 1),
        full(f"{DIM}interactive network light controller{R}", len("interactive network light controller")),
        hdiv(),
        cols(f"{B}{WH}  Command{R}", f"{B}{WH}Description{R}"),
        cmid(),
    ]

    for i, (cmd, desc) in enumerate(cmds):
        lines.append(cols(f"  {CY}{cmd}{R}", f"{DIM}{desc}{R}"))
        if i < len(cmds) - 1:
            lines.append(sdiv())

    lines += [
        hdiv(),
        cols(f"{B}{WH}  Colour names{R}", ""),
        cmid(),
    ]

    for i, (a, b) in enumerate(pairs):
        lines.append(cols(f"  {CY}{a}{R}", f"  {CY}{b}{R}" if b else ""))
        if i < len(pairs) - 1:
            lines.append(sdiv())

    tip = "tip: target a bulb by number or use 'all'  →  dim all 50"
    lines += [
        hdiv(),
        full(f"  {DIM}{tip}{R}", len(f"  {tip}")),
        bot(),
    ]

    print()
    print("\n".join(lines))
    print()


# ─────────────────────────────────────────────────────────────────────────────
# Network helpers
# ─────────────────────────────────────────────────────────────────────────────

def get_broadcast() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        parts = ip.split(".")
        return ".".join(parts[:3]) + ".255"
    except Exception:
        return "192.168.1.255"


async def udp_send(ip: str, msg: bytes, timeout: float = 2.5) -> dict | None:
    loop = asyncio.get_event_loop()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setblocking(False)
    try:
        await loop.sock_sendto(sock, msg, (ip, PORT))
        data, _ = await asyncio.wait_for(loop.sock_recvfrom(sock, 1024), timeout=timeout)
        return json.loads(data)
    except (asyncio.TimeoutError, json.JSONDecodeError):
        return None
    finally:
        sock.close()


async def discover(broadcast: str, timeout: float = 5.0) -> list[str]:
    found: list[str] = []
    loop = asyncio.get_event_loop()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setblocking(False)
    try:
        await loop.sock_sendto(sock, DISCOVERY_MSG, (broadcast, PORT))
        deadline = loop.time() + timeout
        while True:
            rem = deadline - loop.time()
            if rem <= 0:
                break
            try:
                data, addr = await asyncio.wait_for(loop.sock_recvfrom(sock, 1024), timeout=rem)
                ip = addr[0]
                if ip not in found:
                    try:
                        parsed = json.loads(data)
                        if "method" in parsed or "result" in parsed:
                            found.append(ip)
                    except json.JSONDecodeError:
                        pass
            except asyncio.TimeoutError:
                break
    finally:
        sock.close()
    return found


async def get_status(ip: str) -> dict | None:
    resp = await udp_send(ip, STATUS_MSG)
    if resp and "result" in resp:
        return resp["result"]
    return None


def status_line(st: dict | None) -> str:
    if not st:
        return f"{DIM}unknown{R}"
    on     = st.get("state", False)
    dimmer = st.get("dimming", "?")
    r, g, b = st.get("r"), st.get("g"), st.get("b")
    temp   = st.get("temp")
    scene  = st.get("sceneId")
    state_str = f"{GR}ON {R}" if on else f"{RD}OFF{R}"
    bright    = f"  {DIM}{dimmer}%{R}" if dimmer != "?" else ""
    extra = ""
    if r is not None and g is not None and b is not None:
        extra = f"  {DIM}rgb({r},{g},{b}){R}"
    elif temp:
        extra = f"  {DIM}{temp}K{R}"
    elif scene:
        extra = f"  {DIM}scene {scene}{R}"
    return f"{state_str}{bright}{extra}"


# ─────────────────────────────────────────────────────────────────────────────
# pywizlight helper
# ─────────────────────────────────────────────────────────────────────────────

async def pw_set(ip: str, **kwargs) -> bool:
    if not HAS_PYWIZLIGHT:
        return False
    bulb = wizlight(ip)
    try:
        await bulb.turn_on(PilotBuilder(**kwargs))
        return True
    except Exception:
        return False
    finally:
        await bulb.async_close()


# ─────────────────────────────────────────────────────────────────────────────
# Display
# ─────────────────────────────────────────────────────────────────────────────

def print_bulbs(bulbs: list[tuple[int, str, dict | None]]):
    print(f"\n{B}  {'#':<4} {'IP ADDRESS':<18} Status{R}")
    print(f"  {DIM}{'─'*4} {'─'*18} {'─'*32}{R}")
    for idx, ip, st in bulbs:
        print(f"  {YL}{B}{idx:<4}{R} {WH}{ip:<18}{R} {status_line(st)}")
    print()


# ─────────────────────────────────────────────────────────────────────────────
# Command handlers
# ─────────────────────────────────────────────────────────────────────────────

def resolve_targets(arg: str, bulbs: list) -> list[tuple[int, str]]:
    if arg.lower() == "all":
        return [(i, ip) for i, ip, _ in bulbs]
    targets = []
    for part in arg.split(","):
        part = part.strip()
        if part.isdigit():
            n = int(part)
            match = [(i, ip) for i, ip, _ in bulbs if i == n]
            targets.extend(match) if match else print(f"  {RD}No bulb #{n}{R}")
        else:
            print(f"  {RD}Unknown target '{part}' — use a number or 'all'{R}")
    return targets


async def refresh_one(idx: int, ip: str, bulbs_ref: list):
    st = await get_status(ip)
    for i, entry in enumerate(bulbs_ref):
        if entry[0] == idx:
            bulbs_ref[i] = (idx, ip, st)
            break


async def cmd_on(targets, bulbs_ref):
    for idx, ip in targets:
        r = await udp_send(ip, ON_MSG)
        ok = r and r.get("result", {}).get("success")
        print(f"  {GR if ok else RD}{'✓' if ok else '✗'}{R}  #{idx} {ip}  → on")
        await refresh_one(idx, ip, bulbs_ref)


async def cmd_off(targets, bulbs_ref):
    for idx, ip in targets:
        r = await udp_send(ip, OFF_MSG)
        ok = r and r.get("result", {}).get("success")
        print(f"  {GR if ok else RD}{'✓' if ok else '✗'}{R}  #{idx} {ip}  → off")
        await refresh_one(idx, ip, bulbs_ref)


async def cmd_dim(targets, value: str, bulbs_ref):
    try:
        pct = int(value)
        if not 1 <= pct <= 100:
            raise ValueError
    except ValueError:
        print(f"  {RD}Brightness must be 1–100{R}"); return
    for idx, ip in targets:
        if HAS_PYWIZLIGHT:
            ok = await pw_set(ip, brightness=round(pct * 2.55))
        else:
            msg = json.dumps({"method": "setPilot", "params": {"dimming": pct, "state": True}}).encode()
            ok = bool(await udp_send(ip, msg))
        print(f"  {GR if ok else RD}{'✓' if ok else '✗'}{R}  #{idx} {ip}  → brightness {pct}%")
        await refresh_one(idx, ip, bulbs_ref)


async def cmd_color(targets, value: str, bulbs_ref):
    value = value.strip().lower()
    if value in NAMED_COLORS:
        r2, g2, b2 = NAMED_COLORS[value]
    else:
        parts = value.split(",")
        if len(parts) == 3:
            try:
                r2, g2, b2 = int(parts[0]), int(parts[1]), int(parts[2])
            except ValueError:
                print(f"  {RD}Use a colour name or r,g,b  e.g. 255,0,128{R}"); return
        else:
            print(f"  {RD}Unknown colour '{value}'. Type 'help' for names.{R}"); return
    for idx, ip in targets:
        if HAS_PYWIZLIGHT:
            ok = await pw_set(ip, rgb=(r2, g2, b2))
        else:
            msg = json.dumps({"method": "setPilot", "params": {"r": r2, "g": g2, "b": b2, "state": True}}).encode()
            ok = bool(await udp_send(ip, msg))
        print(f"  {GR if ok else RD}{'✓' if ok else '✗'}{R}  #{idx} {ip}  → rgb({r2},{g2},{b2})")
        await refresh_one(idx, ip, bulbs_ref)


async def cmd_temp(targets, value: str, bulbs_ref):
    try:
        k = int(value)
        if not 2200 <= k <= 6500:
            raise ValueError
    except ValueError:
        print(f"  {RD}Temperature must be 2200–6500 K{R}"); return
    for idx, ip in targets:
        if HAS_PYWIZLIGHT:
            ok = await pw_set(ip, colortemp=k)
        else:
            msg = json.dumps({"method": "setPilot", "params": {"temp": k, "state": True}}).encode()
            ok = bool(await udp_send(ip, msg))
        print(f"  {GR if ok else RD}{'✓' if ok else '✗'}{R}  #{idx} {ip}  → {k}K")
        await refresh_one(idx, ip, bulbs_ref)


async def cmd_status(targets, bulbs_ref):
    for idx, ip in targets:
        await refresh_one(idx, ip, bulbs_ref)
    print_bulbs(bulbs_ref)


# ─────────────────────────────────────────────────────────────────────────────
# Main loop
# ─────────────────────────────────────────────────────────────────────────────

async def main():
    print_banner()

    broadcast = get_broadcast()
    print(f"  {DIM}Scanning {broadcast} …{R}", end="", flush=True)
    ips = await discover(broadcast)

    if "192.168.8.36" not in ips:
        ips.insert(0, "192.168.8.36")

    print(f"\r  {GR}✓ Found {len(ips)} bulb(s){R}                        ")

    statuses = await asyncio.gather(*[get_status(ip) for ip in ips])
    bulbs: list[tuple[int, str, dict | None]] = [
        (i + 1, ip, st) for i, (ip, st) in enumerate(zip(ips, statuses))
    ]
    print_bulbs(bulbs)

    while True:
        try:
            raw = input(f"{YL}wiz>{R} ").strip()
        except (EOFError, KeyboardInterrupt):
            print(f"\n  {DIM}bye{R}\n")
            break

        if not raw:
            continue

        parts = raw.split()
        cmd   = parts[0].lower()

        if cmd in ("quit", "exit", "q"):
            print(f"\n  {DIM}bye{R}\n")
            break
        elif cmd == "help":
            print_banner()
        elif cmd == "scan":
            print(f"\n  {DIM}Scanning …{R}", end="", flush=True)
            ips = await discover(broadcast)
            if "192.168.8.36" not in ips:
                ips.insert(0, "192.168.8.36")
            statuses = await asyncio.gather(*[get_status(ip) for ip in ips])
            bulbs = [(i + 1, ip, st) for i, (ip, st) in enumerate(zip(ips, statuses))]
            print(f"\r  {GR}✓ Found {len(ips)} bulb(s){R}                        ")
            print_bulbs(bulbs)
        elif cmd == "on":
            if len(parts) < 2: print(f"  {RD}Usage: on <#|all>{R}")
            else:
                t = resolve_targets(parts[1], bulbs)
                if t: await cmd_on(t, bulbs)
        elif cmd == "off":
            if len(parts) < 2: print(f"  {RD}Usage: off <#|all>{R}")
            else:
                t = resolve_targets(parts[1], bulbs)
                if t: await cmd_off(t, bulbs)
        elif cmd == "dim":
            if len(parts) < 3: print(f"  {RD}Usage: dim <#|all> <1-100>{R}")
            else:
                t = resolve_targets(parts[1], bulbs)
                if t: await cmd_dim(t, parts[2], bulbs)
        elif cmd == "color":
            if len(parts) < 3: print(f"  {RD}Usage: color <#|all> <name|r,g,b>{R}")
            else:
                t = resolve_targets(parts[1], bulbs)
                if t: await cmd_color(t, " ".join(parts[2:]), bulbs)
        elif cmd == "temp":
            if len(parts) < 3: print(f"  {RD}Usage: temp <#|all> <2200-6500>{R}")
            else:
                t = resolve_targets(parts[1], bulbs)
                if t: await cmd_temp(t, parts[2], bulbs)
        elif cmd == "status":
            target_arg = parts[1] if len(parts) > 1 else "all"
            t = resolve_targets(target_arg, bulbs)
            if t: await cmd_status(t, bulbs)
        else:
            print(f"  {RD}Unknown command '{cmd}' — type 'help'{R}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
