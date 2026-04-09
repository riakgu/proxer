# Proxer


## Overview
Proxer is a batch proxy checker for SOCKS5 and HTTP proxies.
Verify proxies visually through browser sessions or test UDP ASSOCIATE support with benchmarking and live monitoring.

### Built With
[![Python][Python]][Python-url] [![Playwright][Playwright]][Playwright-url]


## Features

- **Browser Check** - Visual proxy verification through headed Chromium instances
- **UDP Check** - Quick SOCKS5 UDP ASSOCIATE pass/fail testing
- **UDP Benchmark** - Setup time, concurrent sessions, and burst connect benchmarks
- **UDP Uptime Monitor** - Long-running multi-proxy live monitoring with terminal table
- **Batch Processing** - Configurable batch sizes with concurrent execution
- **JSON Export** - Structured output for all UDP commands via `--output`


## Getting Started

### Prerequisites
* Python >= 3.13

### Installation

1. Clone the repository
   ```sh
   git clone https://github.com/riakgu/proxer.git
   cd proxer
   ```

2. Install dependencies
   ```sh
   uv sync
   ```

3. Install Chromium (only needed for browser checks)
   ```sh
   uv run playwright install chromium
   ```

4. Set up proxy list
   ```sh
   cp proxies.txt.example proxies.txt
   ```

   Edit `proxies.txt` with your proxies (one per line):
   ```
   socks5h://192.168.0.50:10001
   socks5://192.168.0.50:10002
   http://user:pass@proxy.example.com:8080
   203.0.113.1:3128
   ```

   Supported formats: `host:port`, `http://`, `socks5://`, `socks5h://` (with optional `user:pass@`)


## Usage

### Browser Check

Opens Chromium browsers in batches, each bound to a different proxy:

```sh
proxer                                        # default command
proxer check                                  # explicit
proxer check -b 10                            # 10 browsers per batch
proxer check -u https://whoer.net             # custom check URL
```

### UDP Check

Quick SOCKS5 UDP ASSOCIATE verification via DNS ping:

```sh
proxer check-udp                              # check all proxies
proxer check-udp -b 10                        # 10 concurrent per batch
proxer check-udp -t 5                         # 5s timeout per proxy
proxer check-udp -o results.json              # save results to JSON
```

### UDP Benchmark

Deep performance benchmarking (setup time, concurrent sessions, burst connect):

```sh
proxer bench-udp                              # benchmark all (20 sessions each)
proxer bench-udp -n 50                        # 50 sessions per test
proxer bench-udp -o bench.json                # save report to JSON
```

### UDP Uptime Monitor

Long-running multi-proxy monitor with live-updating terminal table:

```sh
proxer uptime-udp                             # monitor indefinitely, ping every 10s
proxer uptime-udp -i 5                        # ping every 5 seconds
proxer uptime-udp -i 5 -d 300                # monitor for 5 minutes
proxer uptime-udp -d 600 -o uptime.json      # 10 min, save report on exit
```

### Shared Flags

| Flag | Default | Description |
|---|---|---|
| `--file`, `-f` | `proxies.txt` | Path to proxy list file |
| `--batch-size`, `-b` | `5` | Proxies per batch |


## Running Tests

```sh
uv run pytest tests/ -v
```


## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.


[Python]: https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white
[Python-url]: https://python.org/
[Playwright]: https://img.shields.io/badge/Playwright-2EAD33?style=for-the-badge&logo=playwright&logoColor=white
[Playwright-url]: https://playwright.dev/python/
