# Lab-Offensive-Sec (`nettool`)

Modular Python/Scapy network security tool and isolated multi-subnet Docker Compose lab for **2IC80 — Laboratory on Offensive Computer Security** (TU/e, 2026–2027 Q2).

> **Rules of Engagement:** All code and experiments in this repository are strictly for authorized, isolated local testing inside our containerized lab (`10.10.0.0/24` ↔ `10.20.0.0/24` and `192.168.50.0/24` ↔ `192.168.60.0/24`). Never run network-interception tools against TU/e infrastructure, third-party services, or unauthorized devices.

---

## Repository Structure

```text
Lab-Offensive-Sec/
├── README.md
├── LICENSE                         # Apache 2.0
├── pyproject.toml                  # Package config (`nettool` console script, src layout)
├── requirements.txt                # Python dependencies (scapy, netfilterqueue, requests)
├── docker-compose.yml              # Primary 2-subnet lab (10.10.0.0/24 <-> 10.20.0.0/24)
├── docker-compose.alt.yml          # Alternate subnet topology (192.168.50.0/24, 3 clients)
├── docs/
│   ├── ARCHITECTURE.md             # Module contracts, lifecycle, and team ownership split
│   └── DOCKER_LAB_PLAN.md          # Detailed lab design & networking notes
├── lab/
│   ├── certs/                      # Automated Lab Root CA + *.lab TLS cert generator (`cert-init`)
│   ├── router/                     # Dedicated Linux L3 router with strict LAN<->WAN forwarding
│   ├── dns-auth/                   # BIND 9 authoritative DNS server for `.lab`
│   ├── dns-recursive/              # BIND 9 caching recursive resolver (`rndc`, DNSSEC/cookie toggles)
│   ├── webserver/                  # Nginx + Flask mock bank/shop/news app (HTTP->HTTPS + HSTS toggle)
│   ├── clients/                    # Automated active (`client1`) and control (`client2`/`client3`) bots
│   ├── client-browser/             # Optional Firefox noVNC GUI container (`--profile gui`)
│   └── tool-node/                  # Debian dev container (Python 3, Scapy, NetfilterQueue, tcpdump)
├── src/
│   └── nettool/
│       ├── __init__.py
│       ├── __main__.py             # `python3 -m nettool` entrypoint
│       ├── cli.py                  # Unified CLI parser, signal handling, and module orchestrator
│       ├── config.py               # Typed configuration & validation (`OperationMode`, `LabToolConfig`)
│       ├── network/
│       │   ├── discovery.py        # Subnet, gateway, and host discovery interfaces
│       │   └── system.py           # Forwarding & firewall state guard interfaces
│       ├── modules/
│       │   ├── base.py             # Abstract `BaseModule` lifecycle contract
│       │   ├── arp.py              # ARP positioning & cache maintenance module stub
│       │   ├── dns.py              # DNS interception & recursive cache testing module stub
│       │   └── http_proxy.py       # Transparent HTTP/HTTPS downgrade proxy module stub
│       └── utils/
│           └── logger.py           # Timestamped stdout logging setup
├── tests/
│   └── test_config.py              # Unit tests for CLI parsing and config validation
└── captures/                       # Bind-mounted to `/captures` for host Wireshark `.pcap` inspection
```

---

## Quickstart

### Prerequisites
- **Docker Desktop** (Windows WSL2 / macOS) or **Docker Engine** + **Docker Compose v2** (Linux)
- Optional: **Wireshark** on your host machine to inspect `.pcap` files saved under `./captures/`

No local `openssl` or Python environment is required—the `cert-init` container generates the Lab Root CA and server certificate on startup, and `tool-node` includes Python 3, Scapy, and `netfilterqueue` pre-installed.

### 1. Start the Isolated Docker Lab

```bash
# Build images and start the primary lab (headless client bots)
docker compose up -d --build

# (Optional) Include the Firefox noVNC browser at http://localhost:3000
docker compose --profile gui up -d --build

# Watch simulated client traffic live
docker compose logs -f client1 client2
```

### 2. Run the `nettool` CLI & Tests Inside `tool-node`

```bash
# Open an interactive shell inside tool-node (mounts ./src -> /app/src)
docker compose exec tool-node bash

# Inspect CLI options
python3 -m nettool --help

# Validate a dry-run configuration without touching network state
python3 -m nettool --dry-run --mode silent --targets 10.10.0.10 --domain shop.lab=10.10.0.66

# Run the unit test suite
python3 -m unittest discover -s /app/tests -v
```

### 3. Test Plug-and-Play Adaptability (Alternate Topology)

Use `docker-compose.alt.yml` to verify automatic discovery and behavior across a different subnet (`192.168.50.0/24` LAN ↔ `192.168.60.0/24` WAN with 3 clients):

```bash
docker compose -f docker-compose.alt.yml up -d --build
docker compose -f docker-compose.alt.yml logs -f client1 client2 client3
docker compose -f docker-compose.alt.yml down
```

### 4. Stop & Reset Lab State

```bash
docker compose down
```

---

## CLI & Operational Modes

`nettool` accepts unified flags for interface selection, module selection, targeting, and operational mode:

| Flag | Default | Description |
|---|---|---|
| `-i`, `--interface` | `auto` | LAN interface to bind (auto-detected when omitted) |
| `-m`, `--mode` | `silent` | `silent` (targeted/low-noise) or `aggressive` (all discovered LAN hosts) |
| `--modules` | `arp,dns,http_proxy` | Comma-separated or repeatable module list |
| `-t`, `--targets` | `auto` | Specific victim IP(s) for targeted operation |
| `-g`, `--gateway` | `auto` | Override gateway IP (auto-detected from routing table by default) |
| `-d`, `--domain` | `{}` | Repeatable `DOMAIN=IP` mapping for DNS handling |
| `--proxy-port` | `8080` | Local listener port for the transparent HTTP proxy |
| `--interval` | `2.0` | Periodic refresh interval in seconds |
| `--dry-run` | `false` | Validate CLI arguments, log resolved config, and exit `0` |

### Module Architecture Overview

| Component | Path | Responsibility |
|---|---|---|
| **Discovery & System Guard** | `src/nettool/network/` | Auto-detect interface, subnet, gateway, and LAN peers (`discovery.py`); snapshot/restore sysctl forwarding and firewall rules (`system.py`). |
| **ARP Module** | `src/nettool/modules/arp.py` | Bidirectional Layer-2 positioning, periodic cache maintenance (`silent` vs `aggressive`), and clean ARP restoration on exit. |
| **DNS Module** | `src/nettool/modules/dns.py` | UDP/53 packet inspection (`NFQUEUE` + Scapy), selective domain mapping, and recursive resolver cache testing against `dns-recursive`. |
| **HTTP Proxy Module** | `src/nettool/modules/http_proxy.py` | Transparent HTTP-to-HTTPS mediation, `https://` redirect/link rewriting, and `Strict-Transport-Security` / `Secure` cookie analysis. |
| **CLI Orchestrator** | `src/nettool/cli.py` | Argument parsing, validation, `SIGINT`/`SIGTERM` signal handling, and guaranteed teardown via `ExitStack`. |

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the exact Python interfaces (`BaseModule`, `LabToolConfig`, `NetworkContext`) and suggested work split.

---

## Useful Lab Utilities

### Inspect or Flush the Recursive DNS Cache (`dns-recursive`)

```bash
# Dump current BIND 9 cache entries
docker compose exec dns-recursive rndc dumpdb -cache
docker compose exec dns-recursive cat /var/cache/bind/named_dump.db

# Flush the recursive resolver cache
docker compose exec dns-recursive rndc flush
```

### Toggle Security Defenses for Analysis

- **HSTS (`webserver`):** Set `ENABLE_HSTS: "true"` in `docker-compose.yml` and run `docker compose up -d webserver` to test browser/client downgrade protection.
- **DNSSEC / DNS Cookies (`dns-recursive`):** Adjust `DNSSEC_VALIDATION` (`no`/`yes`/`auto`) and `SEND_COOKIE` (`no`/`yes`) in `docker-compose.yml` and run `docker compose up -d dns-recursive`.

### Capture `.pcap` Traces for Wireshark

```bash
# Capture LAN traffic from tool-node
docker compose exec tool-node tcpdump -i eth0 -w /captures/lan-demo.pcap

# Capture routed LAN<->WAN traffic on router
docker compose exec router tcpdump -i any -w /captures/router-demo.pcap
```

---

## Team Workflow & Course Milestones

- **Branching:** Keep `main` working at all times. Develop each module on a focused feature branch (`feat/discovery`, `feat/arp`, `feat/dns`, `feat/http-proxy`) and open a PR for teammate review so every group member understands the full codebase ahead of the oral Q&A.
- **Commit hygiene:** Do not commit generated certificates (`lab/certs/out/`) or packet captures (`captures/*.pcap`); both are ignored in `.gitignore`.
- **Key Deadlines:**
  - **7 December 2026:** Midterm code deliverable on Canvas (working proof-of-work pushed to this GitHub repository).
  - **17 January 2027:** Final deliverable on Canvas (final code in this repo, ≤ 2500-word technical report including the mandatory *AI usage disclosure*, and ≤ 3-minute voiced demo video).

---

## Running notes

Assuming you've already run `docker compose up -d --build`

### Verifying DNS poisoning Works (poisoning client when it queries recursive DNS cache)

```bash
# 1. Record tool-node's MAC and flush the resolver cache, so the "before" answer below is guaranteed fresh.
TOOL_MAC=$(docker compose exec -T tool-node cat /sys/class/net/eth0/address | tr -d '\r')
echo "tool-node MAC: $TOOL_MAC"
docker compose exec dns-recursive rndc flush

# ask for address of the shop (before poisoning)
docker compose exec client1 nslookup shop.lab 10.10.0.53
# [...] 10.20.0.80

# ARP-redirect client1's view of the resolver (10.10.0.53) to tool-node. This is what puts tool-node in the query path.
docker compose exec client1 ip neigh replace 10.10.0.53 lladdr "$TOOL_MAC" dev eth0

# Start the DNS module. --dns-spoof-role client is for faking client->cache query, --dns-spoof-role resolver is for cache->authorative query
docker compose exec tool-node bash -c '
  python3 -m nettool --modules dns --interface eth0 \
    --domain shop.lab=10.10.0.66 --dns-spoof-role client
'
```

Leave the above running, then open another terminal and perform a lookup on client again

```bash
# The spoofed one
docker compose exec client1 nslookup shop.lab 10.10.0.53
# [...] 10.10.0.66 <- Tool node's address

# The other non-spoofed one
docker compose exec client1 nslookup bank.lab 10.10.0.53
# [...] 10.20.0.80 <- real configured bank.lab address
```
