# 2IC80 Docker Lab Implementation Plan

A lightweight, reproducible, 100% isolated Docker Compose network testbed for developing, testing, and demonstrating our 2IC80 default project (ARP cache handling, DNS resolution/caching, and HTTP-to-HTTPS traffic interception/downgrade).

---

## 1. Overview & Goals

- **Zero external leakage:** All simulated LAN and WAN traffic stays strictly offline inside the lab—`router` drops its default route and restricts `iptables FORWARD` exclusively to `LAN <-> WAN` (`10.10.0.0/24 <-> 10.20.0.0/24`), completely isolating the lab from university, home, or internet hosts.
- **Identical across every teammate's laptop:** One Git-tracked `docker-compose.yml` replaces multi-GB VM images and avoids OS/VirtualBox differences across Windows (WSL2), macOS, and Linux.
- **Fast resets & clean experimentation:** `docker compose down && docker compose up` resets ARP neighbor tables, DNS caches, and firewall/routing state in seconds.
- **Multi-topology adaptability:** Includes a secondary Compose file (`docker-compose.alt.yml`) on a different subnet and host count so we can verify plug-and-play adaptability without modifying tool source code.
- **Active simulated traffic:** Automated client bots generate continuous ARP, DNS, and HTTP→HTTPS login flows so network state stays realistic rather than idle.

---

## 2. Network Topology

```text
                LAN (Docker bridge: 10.10.0.0/24)
  ┌────────────────────────────────────────────────────────────────────────────┐
  │                                                                            │
  │  ┌──────────────┐  ┌──────────────┐  ┌────────────────────┐  ┌──────────┐  │
  │  │   client1    │  │   client2    │  │  client-browser    │  │ tool-node│  │
  │  │  10.10.0.10  │  │  10.10.0.11  │  │    10.10.0.12      │  │10.10.0.66│  │
  │  │ (Active Bot) │  │(Control Bot) │  │ (GUI --profile gui)│  │ (Scapy)  │  │
  │  └──────┬───────┘  └──────┬───────┘  └─────────┬──────────┘  └────┬─────┘  │
  │         │                 │                    │   (also on       │        │
  │         └─────────────────┴────────────────────┼─── gui-mgmt ─────┼────────┘
  │                                                │   127.0.0.1:3000)│
  │                                    ┌───────────┴──────────┐       │
  │                                    │    dns-recursive     │       │
  │                                    │      10.10.0.53      │       │
  │                                    │  (BIND 9 / Unbound)  │       │
  │                                    └───────────┬──────────┘       │
  │                                                │                  │
  └────────────────────────────────────────────────┼──────────────────┘
                                                   │ eth0: 10.10.0.254
                                         ┌─────────┴─────────┐
                                         │      router       │
                                         │ (Linux ip_forward)│
                                         └─────────┬─────────┘
                                                   │ eth1: 10.20.0.254
  ┌────────────────────────────────────────────────┼──────────────────┐
  │                                                │                  │
  │                                    ┌───────────┴──────────┐       │
  │                                    │                      │       │
  │                          ┌─────────┴─────────┐  ┌─────────┴───────┴─┐
  │                          │     dns-auth      │  │     webserver     │
  │                          │    10.20.0.53     │  │    10.20.0.80     │
  │                          │ (CoreDNS / BIND9) │  │  (Nginx + Flask)  │
  │                          └───────────────────┘  └───────────────────┘
  │                                                                   │
                WAN (Docker bridge: 10.20.0.0/24)
```

### Why a dedicated `router` container instead of Docker's `.1` gateway?
In Docker Desktop (Windows/macOS), the `.1` address on a bridge network belongs to the Docker host VM kernel rather than a normal network peer, which can behave unpredictably during Layer-2 experiments. Putting a dedicated Linux `router` container at `.254` on both `lan` and `wan` gives us full control over ARP, forwarding, `tcpdump` captures, and routing tables across two genuine L3 subnets.

---

## 3. Container Specifications

| Container | Network(s) & IP(s) | Image / Stack | Key Settings & Purpose |
|---|---|---|---|
| **`router`** | `lan`: `10.10.0.254`<br>`wan`: `10.20.0.254` | Minimal Debian/Alpine (`iproute2`, `tcpdump`) | Dedicated L3 router between `lan` and `wan` (`net.ipv4.ip_forward=1`, `cap_add: [NET_ADMIN]`). No NAT needed so source/dest IPs remain clean in captures. |
| **`dns-auth`** | `wan`: `10.20.0.53` | **BIND 9** | Authoritative DNS server for our `.lab` test zone (`bank.lab`, `shop.lab`, `news.lab` → `10.20.0.80`, TTL `300s`). |
| **`dns-recursive`** | `lan`: `10.10.0.53` | **BIND 9** | Caching recursive resolver. Forwards `.lab` queries through `router` to `10.20.0.53` and caches responses for their TTL. DNSSEC validation and DNS cookies are configurable (`no` by default for baseline testing, toggleable for analysis). |
| **`webserver`** | `wan`: `10.20.0.80` | **Nginx** + lightweight **Flask** app | Port `80` serves an HTTP landing page redirecting (`301`/`302`) or linking to `https://bank.lab/login`. Port `443` serves HTTPS using a cert signed by our Lab Root CA, a mock login form that sets a session cookie, and an `/account` page. Exposes an `ENABLE_HSTS` env var (`false` default / `true` for defense testing). |
| **`client1`** | `lan`: `10.10.0.10` | Python (`requests`, `beautifulsoup4`), `dig`, Lab Root CA | **Automated Active User Simulator.** Continuously generates realistic browsing/login traffic every 5–10s (details below). |
| **`client2`** | `lan`: `10.10.0.11` | Python (`requests`), `dig`, Lab Root CA | **Automated Background / Control Client.** Resolves domains and fetches pages every 8–12s to keep ARP entries alive and verify targeted vs. broadcast behavior and recursive DNS cache state. |
| **`client-browser`** | `lan`: `10.10.0.12`<br>`gui-mgmt`: dynamic *(profile `gui`)* | `lscr.io/linuxserver/firefox` | **Optional Real Browser (noVNC).** Exposed only on `127.0.0.1:3000` for interactive testing and recording the 3-minute demo video. Pre-configured with Lab Root CA via Firefox `policies.json` and configurable HTTPS-Only preference. |
| **`tool-node`** | `lan`: `10.10.0.66` | Debian/Ubuntu + Python 3, Scapy, `python3-netfilterqueue`, `iptables`, `iproute2`, `tcpdump`, Lab Root CA | **Development & Testing Node.** Mounts `./src` and `./captures` (for host Wireshark inspection). Runs with `cap_add: [NET_ADMIN, NET_RAW]` and `net.ipv4.conf.all.send_redirects=0`. |

### How Simulated Clients Work

1. **`client1` (`10.10.0.10` — Active User Bot):**
   - Loops every **5–10 seconds** (with slight jitter):
     1. Resolves `bank.lab` directly against `10.10.0.53` (UDP/53) so every cycle exercises DNS resolution/caching.
     2. Sends an initial request to **`http://bank.lab/`**—**never** hardcoding `https://`.
     3. Dynamically follows HTTP redirects (`301`/`302`) and parses HTML `<form action="...">` / `<a href="...">` targets using `BeautifulSoup`.
     4. Submits dummy credentials (`alice` / `LabPassword123`) to the discovered login action URL, stores the returned session cookie, and requests `/account`.
     5. Periodically requests **`http://shop.lab/`** as well so multi-domain DNS/HTTP tests work simultaneously.
     6. Prints concise, timestamped one-line logs showing the resolved IP, scheme used (`HTTP` vs `HTTPS`), and HTTP status code for easy monitoring and video capture.

2. **`client2` (`10.10.0.11` — Background / Control Client):**
   - Loops every **8–12 seconds**:
     1. Resolves `shop.lab` and `bank.lab` via `dns-recursive` (`10.10.0.53`) and requests `http://news.lab/`.
     2. Keeps its own ARP entry for `router` (`10.10.0.254`) and `dns-recursive` (`10.10.0.53`) active (`REACHABLE` / `STALE` / `PROBE`).
     3. Acts as our control host: when targeting only `client1`, `client2`'s ARP cache should remain unmodified; when testing recursive DNS cache behavior on `dns-recursive`, `client2` immediately picks up cached records without touching `client2`'s ARP cache.

---

## 4. Key Docker Networking Details & Pitfalls Addressed

| Pitfall | How Our Setup Solves It |
|---|---|
| **Accidental traffic outside lab** | Docker Engine 28+/29+ drops cross-subnet IPv4 frames on `internal: true` bridges before they reach a custom router container. Instead, `lan` and `wan` use standard Docker bridges and offline isolation is enforced directly on `router`: its default route is removed and `iptables` sets `FORWARD DROP` except between `LAN_SUBNET` and `WAN_SUBNET`. |
| **noVNC UI unreachable from host** | Attach `client-browser` *only* (when `--profile gui` is active) to a second `gui-mgmt` bridge solely for publishing `127.0.0.1:3000:3000` to localhost, while keeping an explicit `10.20.0.0/24` route pointed via `10.10.0.254` on `lan` so all `.lab` web/DNS traffic still goes through `router`. |
| **Docker bypassing `router` via default `.1` gateway** | Container entrypoints explicitly set routing via `router`:<br>• LAN containers (`client1`, `client2`, `client-browser`, `dns-recursive`, `tool-node`): `ip route replace default via 10.10.0.254` (plus `ip route replace 10.20.0.0/24 via 10.10.0.254` on `client-browser`)<br>• WAN containers (`dns-auth`, `webserver`): `ip route replace default via 10.20.0.254` |
| **Docker's embedded DNS (`127.0.0.11`) hiding UDP/53 traffic** | On custom Docker bridges, Docker rewrites `/etc/resolv.conf` to `127.0.0.11`, resolving queries internally without crossing `eth0`. Client entrypoints explicitly overwrite `/etc/resolv.conf` at startup with `nameserver 10.10.0.53` so DNS queries actually traverse the LAN. |
| **Linux kernel ICMP Redirects** | Set `net.ipv4.conf.all.send_redirects=0` (and `default.send_redirects=0`) on `tool-node` so the kernel doesn't emit ICMP Redirects instructing victims to bypass it. |
| **Untrusted HTTPS certs breaking baseline TLS** | An automated `cert-init` container (`certs/Dockerfile` + `certs/generate_certs.sh`) generates a single **Lab Root CA** and signs the `webserver` leaf certificate (`bank.lab`, `shop.lab`, `news.lab`) into `./certs/out` on startup—no local `openssl` required. The Lab Root CA is installed in the trust stores of `client1`, `client2`, `tool-node`, and Firefox `policies.json` in `client-browser`. |
| **Host Wireshark cannot attach to Docker Desktop bridges on Windows/macOS** | Mount `./captures:/captures` inside `tool-node` (and optionally `router`), record with `tcpdump -w /captures/run.pcap`, and open the `.pcap` directly in Wireshark on the host. |

---

## 5. Proposed Folder Structure

```text
Lab-Offensive-Sec/
├── README.md                   # Repo overview, quickstart & CLI reference
├── LICENSE                     # Apache 2.0
├── pyproject.toml              # Package config (`nettool`)
├── requirements.txt
├── docker-compose.yml          # Primary 2-subnet lab (10.10.0.0/24 <-> 10.20.0.0/24)
├── docker-compose.alt.yml      # Alternate subnet topology (192.168.50.0/24, 3 clients)
├── docs/
│   ├── ARCHITECTURE.md         # Module contracts & team ownership split
│   └── DOCKER_LAB_PLAN.md      # This implementation plan
├── lab/
│   ├── certs/
│   │   ├── Dockerfile          # Automated cert-init container (Alpine + openssl)
│   │   ├── generate_certs.sh   # Generates Lab Root CA + leaf cert for *.lab domains
│   │   └── out/                # Gitignored generated certs/keys
│   ├── router/
│   │   ├── Dockerfile
│   │   └── entrypoint.sh       # Enforces LAN<->WAN forwarding & drops default route
│   ├── dns-recursive/
│   │   ├── Dockerfile          # BIND 9 caching resolver + rndc support
│   │   ├── named.conf.template
│   │   └── entrypoint.sh       # Sets default route via 10.10.0.254 and starts named
│   ├── dns-auth/
│   │   ├── Dockerfile          # BIND 9 authoritative DNS server
│   │   ├── named.conf
│   │   ├── db.lab.template     # Zone template for bank.lab, shop.lab, news.lab
│   │   └── entrypoint.sh       # Sets default route via 10.20.0.254 and starts named
│   ├── webserver/
│   │   ├── Dockerfile
│   │   ├── nginx.conf.template # HTTP (80) + HTTPS (443) reverse proxy, ENABLE_HSTS toggle
│   │   ├── app.py              # Flask mock bank/shop/news app (/, /login, /account)
│   │   └── entrypoint.sh
│   ├── clients/
│   │   ├── Dockerfile          # Python + requests + bs4 + dig + Lab Root CA
│   │   ├── entrypoint.sh       # Sets route -> 10.10.0.254 & /etc/resolv.conf -> 10.10.0.53
│   │   └── simulate_user.py    # Configurable via CLIENT_ROLE, BANK_URL, INTERVAL, etc.
│   ├── client-browser/
│   │   ├── Dockerfile          # lscr.io/linuxserver/firefox + policies.json (Lab Root CA)
│   │   ├── policies.json       # Installs Lab Root CA & sets HTTPS-Only default off
│   │   └── custom-cont-init.d/ # Sets 10.20.0.0/24 route via 10.10.0.254 & /etc/resolv.conf
│   └── tool-node/
│       ├── Dockerfile          # Python 3, Scapy, netfilterqueue, iptables, tcpdump, Root CA
│       └── entrypoint.sh       # Sets route -> 10.10.0.254 & disables send_redirects
├── src/nettool/                # Mounted into tool-node:/app/src (Python package)
├── tests/                      # Mounted into tool-node:/app/tests (unittest suite)
└── captures/                   # Mounted into tool-node:/captures (gitignored .pcap outputs)
```

---

## 6. Step-by-Step Build & Verification Plan

### Build Phases (Target: Ready Before Midterm Deliverable on Mon 7 Dec 2026)

1. **Phase A — Certificates, Networks & Router**
   - Write `certs/generate_certs.sh` to generate the Lab Root CA and SAN certificate covering `bank.lab`, `shop.lab`, and `news.lab`.
   - Define `lan` (`10.10.0.0/24`), `wan` (`10.20.0.0/24`), `gui-mgmt`, and `router` in `docker-compose.yml`.
2. **Phase B — DNS Infrastructure (`dns-auth` + `dns-recursive`)**
   - Configure `dns-auth` at `10.20.0.53` with `.lab` A records (`TTL 300s`).
   - Configure `dns-recursive` at `10.10.0.53` to resolve `.lab` via `10.20.0.53` through `router` and cache answers.
3. **Phase C — Web Application (`webserver`)**
   - Build the Nginx + Flask service (`http://bank.lab/` → redirect/link to `https://bank.lab/login` → cookie-backed `/account`), plus `ENABLE_HSTS` toggle (`true`/`false`).
4. **Phase D — Simulated Clients & Optional Browser (`client1`, `client2`, `client-browser`)**
   - Implement `clients/simulate_user.py` for active (`client1`) and control (`client2`) loops.
   - Add the `--profile gui` `client-browser` service with `policies.json` Root CA trust.
5. **Phase E — Tool Node & Alternate Topology (`tool-node`, `docker-compose.alt.yml`)**
   - Configure `tool-node` with Python/Scapy/NetfilterQueue/tcpdump and bind mounts for `./src` and `./captures`.
   - Create `docker-compose.alt.yml` (e.g., `192.168.50.0/24` with 3 clients) for later plug-and-play testing.

### Baseline Verification Checklist

Before running any project code, verify all six checks pass on a clean `docker compose up -d --build`:

1. **L3 Routing:** From `client1`, `ping -c 2 10.20.0.80` succeeds and `traceroute -n 10.20.0.80` shows hop 1 = `10.10.0.254` (`router`).
2. **ARP Tables:** On `client1`, `ip neigh` lists `10.10.0.254` and `10.10.0.53` with their real container MAC addresses.
3. **DNS Recursion & Caching:** From `client1`, `dig bank.lab` returns `10.20.0.80` from `SERVER: 10.10.0.53#53` (confirming it did **not** hit `127.0.0.11`), and a second `dig bank.lab` shows a decreasing TTL.
4. **HTTP → HTTPS Flow:** From `client1`, `curl -i http://bank.lab/` returns a `301`/`302` redirect to `https://bank.lab/...`, and `curl -L http://bank.lab/` completes TLS verification cleanly without `-k`.
5. **Automated Traffic Loops:** `docker compose logs -f client1 client2` shows steady periodic resolution and HTTPS logins from `client1` and control requests from `client2`.
6. **Optional GUI Browser:** Running `docker compose --profile gui up -d` makes Firefox accessible at `http://localhost:3000`, where visiting `http://bank.lab/` loads cleanly with a trusted Lab Root CA lock icon.

---

## 7. Finalized Decisions & Remaining Team Checks

1. **DNS software choice (Finalized — BIND 9):** Both `dns-auth` and `dns-recursive` use **BIND 9**, giving realistic recursion, TTL caching, `rndc flush` / `rndc dumpdb -cache`, and toggleable DNSSEC / DNS cookie settings.
2. **Webserver stack (Finalized — Nginx + Flask):** **Nginx + Flask** was selected over static Nginx so `webserver` serves real `POST /login` forms, `Set-Cookie: HttpOnly; Secure` session cookies, authenticated `/account` state, and toggleable `ENABLE_HSTS`.
3. **Automated certificate generation (Finalized — `cert-init`):** A lightweight Alpine `cert-init` container generates the Lab Root CA and server cert automatically on startup, so teammates do not need local `openssl`.
4. **Host OS check:** Confirm everyone's local Docker setup (Windows WSL2 / macOS / Linux) supports `NET_ADMIN`, `NET_RAW`, and `python3-netfilterqueue` inside `tool-node`.
5. **Group ownership:** Assign who owns each module inside `./src` (ARP discovery/poisoning, DNS spoofing/cache poisoning, HTTP/HTTPS proxy, CLI orchestrator & modes).
