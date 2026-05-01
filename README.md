# WiZ Bulb CLI 💡

A terminal interface for controlling WiZ smart bulbs on your local network.

## Setup

```bash
pip install pywizlight   # optional but recommended
python3 wizcli.py
```

## Commands

| Command | Description |
|---|---|
| `scan` | Re-scan network for bulbs |
| `on <#\|all>` | Turn on bulb(s) |
| `off <#\|all>` | Turn off bulb(s) |
| `dim <#\|all> <1-100>` | Set brightness % |
| `color <#\|all> <name\|r,g,b>` | Set colour |
| `temp <#\|all> <2200-6500>` | Set colour temperature in Kelvin |
| `status [#\|all]` | Refresh and show status |
| `help` | Show command reference |
| `quit` | Exit |

**Colour names:** `red` `green` `blue` `white` `warm` `yellow` `purple` `pink` `orange` `cyan`

## Notes

- Bulbs must be on the same network as your machine
- Without `pywizlight`, colour and temperature commands fall back to raw UDP
