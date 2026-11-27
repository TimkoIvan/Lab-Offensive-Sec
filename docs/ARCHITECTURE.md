# `nettool` Architecture & Implementation Guide

This document defines the shared Python interfaces in `src/nettool/` so teammates can implement modules independently in parallel without breaking integration.

---

## 1. Core Contracts

### `LabToolConfig` (`src/nettool/config.py`)
Validated immutable configuration parsed by `cli.parse_config()`:
- `interface`: Interface name (`None` = auto-detect)
- `mode`: `OperationMode.SILENT` (`"silent"`) or `OperationMode.AGGRESSIVE` (`"aggressive"`)
- `modules`: Tuple of enabled `ModuleName` entries (`arp`, `dns`, `http_proxy`)
- `targets`: Tuple of target IPv4 strings (empty = auto-selected based on mode)
- `gateway`: Gateway IP override (`None` = auto-detect)
- `domains`: `dict[str, str]` mapping target domain names to destination IPs
- `proxy_port`: Local port for the HTTP proxy (`1..65535`, default `8080`)
- `interval_sec`: Periodic refresh cadence in seconds (`> 0`, default `2.0`)
- `dry_run`: Validate and print config without touching network state
- `log_level`: Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`)

### `NetworkContext` (`src/nettool/network/discovery.py`)
Produced once at startup by `build_network_context(interface, gateway)`:
- `interface`, `local_ip`, `local_mac`, `subnet_cidr`
- `gateway_ip`, `gateway_mac`
- `hosts`: `list[HostInfo(ip, mac)]` of active peers discovered on the LAN

Because `NetworkContext` is discovered dynamically at runtime, modules never hardcode `10.10.0.x` or `192.168.50.x` addresses and automatically adapt between `docker-compose.yml` and `docker-compose.alt.yml`.

### `BaseModule` (`src/nettool/modules/base.py`)
Every module (`ArpModule`, `DnsModule`, `HttpProxyModule`) inherits from `BaseModule(config, context)` and implements four lifecycle methods:
1. `setup()` — Verify prerequisites, bind sockets/queues, or insert temporary hooks.
2. `start()` — Launch non-blocking background worker thread(s) or event loop.
3. `stop()` — Signal worker threads/loops to terminate promptly.
4. `cleanup()` — Restore original host and network state (ARP caches, `/proc/sys/net/ipv4/ip_forward`, temporary `iptables` rules).

`BaseModule` implements Python context-manager semantics (`__enter__` / `__exit__`), and `cli.main()` mounts all enabled modules inside `contextlib.ExitStack` so `stop()` and `cleanup()` always run in reverse order on `Ctrl+C`, `SIGTERM`, or exceptions.

---

## 2. Suggested Team Ownership Split

| Member / Owner | Files Owned | Done Criteria |
|---|---|---|
| **Person 1 — Discovery & System Guard** | `src/nettool/network/discovery.py`, `src/nettool/network/system.py` | Auto-detects `eth0`, subnet, `router` MAC/IP, and live hosts on both Compose topologies; safely snapshots/restores forwarding & `iptables` state. |
| **Person 2 — ARP Module** | `src/nettool/modules/arp.py` | Implements `silent` (targeted, low-cadence) and `aggressive` (LAN-wide) cache maintenance without breaking victim connectivity, plus clean restoration on exit. |
| **Person 3 — DNS Module** | `src/nettool/modules/dns.py` | Intercepts forwarded UDP/53 queries via `NFQUEUE` + Scapy (avoiding upstream race conditions), maps configured `--domain` entries, and supports testing `dns-recursive` cache persistence. |
| **Person 4 — HTTP Proxy & CLI Polish** | `src/nettool/modules/http_proxy.py`, `src/nettool/cli.py`, `tests/` | Mediates client HTTP ↔ upstream HTTPS on `proxy_port`, rewrites `https://` links/redirects and strips `Strict-Transport-Security` / `Secure` flags, handles compression/loops, and expands tests. |

> **Shared Knowledge Rule:** Everyone reviews each other's PRs and runs the full end-to-end demo locally before the oral exam, since any member can be questioned on any module.

---

## 3. Milestone Checklist

- [ ] **Milestone 1 (Pre-Dec 7):** `discovery.py` + `system.py` + `arp.py` working end-to-end inside `docker-compose.yml` (`client1` maintains `account=200` with traffic visible in `tool-node`).
- [ ] **Milestone 2 (Dec 7 Midterm):** Clean PRs merged to `main` and GitHub repo submitted on Canvas.
- [ ] **Milestone 3 (Week 5–6):** `dns.py` + `http_proxy.py` integrated under `cli.py`, supporting `--mode silent` vs `--mode aggressive`, `--modules`, and clean teardown.
- [ ] **Milestone 4 (Week 7):** Verified plug-and-play against `docker-compose.alt.yml` (`192.168.50.0/24`), defense tests (`ENABLE_HSTS=true`, `DNSSEC_VALIDATION`, `SEND_COOKIE`), `.pcap` evidence collected, ≤ 3-min video recorded, ≤ 2500-word report finalized.
