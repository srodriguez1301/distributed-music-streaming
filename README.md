# Spotifice — Distributed Music Streaming

A university engineering project that implements a distributed audio-streaming platform using **Python, ZeroC Ice 3.7, IceStorm and GStreamer**. Its purpose is to explore communication between remote components, session-based access control, and event-driven service discovery.

> Individual laboratory project — Distributed Systems, University of Castilla-La Mancha (UCLM), academic year 2025–2026. This is a portfolio copy of an academic implementation, not a production streaming service. Publication of the source remains subject to permission from the course authors.

## Highlights

- Modular client-server architecture with distributed Ice objects and Slice-defined interfaces.
- Pull-based audio streaming: the renderer requests chunks as playback consumes data.
- Remote playback control: play, pause, stop, next, previous, repeat and status; track and playlist browsing.
- User authentication and per-session streaming objects.
- Asynchronous media lookup and periodic service announcements using IceStorm publish/subscribe.
- Service directory that records announced servers and renderers.
- GStreamer playback integration and multithreaded processing.

## Architecture

```mermaid
flowchart LR
    C["MediaControl<br/>CLI client"]
    S["MediaServer<br/>Library, authentication, sessions"]
    R["MediaRender<br/>Playback controller"]
    D["MediaDirectory<br/>Service inventory"]
    I["IceStorm<br/>Event broker"]
    G["GStreamer<br/>Audio pipeline"]
    F[("Local files<br/>MP3, playlists, user records")]

    C -->|"RPC: browse, authenticate"| S
    C -->|"RPC: playback commands"| R
    R -->|"RPC: open stream, request chunks"| S
    S --> F
    R --> G
    C -->|"Publish media query"| I
    I -->|"FinderTopic"| S
    S -.->|"Search result callback"| C
    S -->|"Availability announcements"| I
    R -->|"Availability announcements"| I
    I -->|"DiscoveryTopic"| D
```

The client controls the renderer and authenticates against the media server. The renderer then retrieves audio chunks through its authenticated streaming session. IceStorm distributes search requests and service announcements independently of the direct RPC calls.

## Technology stack

| Area | Technology |
| --- | --- |
| Application | Python 3.10+ |
| Distributed middleware | ZeroC Ice 3.7, Slice, object proxies, RPC |
| Event communication | IceStorm, publish/subscribe, callbacks |
| Multimedia | GStreamer, PyGObject, MP3 |
| Data | JSON, local files |
| Development | Git, Linux, Make, pytest |

## Repository structure

| File / directory | Responsibility |
| --- | --- |
| `media_server.py` | Media catalogue, playlists, authentication, sessions and media lookup |
| `media_render.py` | Streaming client, playback states and playback controls |
| `media_control.py` | Interactive command-line client |
| `media_directory.py` | Service announcements and directory queries |
| `gst_player.py` | GStreamer playback and buffer integration |
| `spotifice_v0.ice` to `spotifice_v3.ice` | Original incremental interface specifications; v3 is the active version |
| `*.config` | Local service and broker configuration |
| `playlists/` | Local demonstration playlist |
| `test/` | Original academic test sources, including legacy tests |
| `patches/local-demo.patch` | Small, optional compatibility patch for local execution |
| `legacy/` | Archived starter README and older launch/client helpers |

## Local demonstration

**Validation status:** the setup was checked against the source, the Ice 3.7 documentation and Debian 12 package information. The demo media generation, Python syntax, patch applicability, example credential digest and ignore rules were tested. Full multi-process execution has **not** been verified: the review environment did not contain Ice 3.7 or its GStreamer Python stack. The steps below are a proposed local smoke test, not a claim that the system has passed runtime tests.

### 1. Requirements

Use a Debian 12 (Bookworm) Linux environment with Python 3.10 or later and Ice **3.7**. On Windows, a Debian 12 virtual machine with audio support is a suitable option. Run all commands from the repository root in that environment.

```bash
sudo apt update
sudo apt install git make ffmpeg python3 python3-zeroc-ice \
  zeroc-ice-all-dev zeroc-ice-all-runtime python3-gi \
  gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base \
  gstreamer1.0-plugins-good gstreamer1.0-plugins-ugly python3-pytest
```

Use the distribution Python interpreter, since Ice and PyGObject are installed as system packages. An audio output device is required for GStreamer's default audio sink.

Check dependencies before starting:

```bash
python3 --version
python3 -c "import Ice, IceStorm, gi; print(Ice.stringVersion())"
command -v icebox
ffmpeg -version
```

### 2. Prepare demo data

```bash
make demo
```

This creates two silent MP3 files locally, an IceStorm database directory and a local user file from the example. It does not download any music. The files are intentionally silent; playback can be checked through the CLI status. For audible testing, place your own authorized MP3 files in `media/` before starting the server; adjust the demo playlist if needed.

The example user is `user` and its intentionally public demo password is `secret`, matching the original academic client. Do not use any real credentials.

### 3. Apply the local smoke-test patch

The original Python files are preserved byte-for-byte in the archive. For a local demonstration, apply the supplied patch once:

```bash
git apply --check patches/local-demo.patch
git apply patches/local-demo.patch
```

The patch provides a reachable finder callback adapter, changes the demo lookup to the included playlist, and supplies a missing command-line entry point for the directory. Reverse it with `git apply -R patches/local-demo.patch` to restore the submitted code. The revised configuration also uses fixed local identities, distinct ports and a named client callback endpoint.

### 4. Start the components

Open five separate terminals in the repository root. Start the broker first and wait for it to be ready; then start the directory, server and renderer, allowing each to initialize before starting the client.

```bash
# Terminal 1 — IceStorm broker
icebox --Ice.Config=icebox.config
```

```bash
# Terminal 2 — discovery directory
python3 media_directory.py directory.config
```

```bash
# Terminal 3 — media server
python3 media_server.py server.config
```

```bash
# Terminal 4 — media renderer
python3 media_render.py render.config
```

```bash
# Terminal 5 — interactive client
python3 media_control.py control.config
```

The local configuration uses port 9999 for the IceStorm topic manager, 10003 for its publisher, 10000 for the server, 10001 for the renderer and 10002 for the directory. Callback adapters use dynamically allocated local ports. Do not expose these endpoints publicly.

### 5. Smoke-test checklist

- Look for the finder result for `demo-playlist` (the client has a static-proxy fallback).
- Confirm the client reports successful authentication and renderer binding.
- Select option 2 and enter `demo-playlist`.
- Try `play`, `status`, `pause`, `play`, `next`, `previous`, `repeat` and `stop`.
- Check the directory logs for server and renderer announcements (up to 15 seconds between periodic announcements).
- Enter `exit` to close the client session, then stop the other terminals with Ctrl+C, stopping IceStorm last.

These are expected checks, not observed test results. The archived `legacy/run-v1.sh` predates IceStorm and is not the recommended launcher.

## Testing and known limitations

The original pytest sources are included for reference. Several tests still target the pre-authentication interface, assume static proxies and omit the IceStorm dependency. Original audio fixtures were deliberately excluded from this portfolio copy; the legacy test suite requires migration to the v3 API and suitable authorized/generated fixtures before it can serve as a regression suite. No passing test count or runtime performance claim is made.

Authentication follows the teaching specification: salted MD5 in JSON and plain TCP without TLS. This is **not production-grade security**. A real system would require a modern password hashing scheme, secure credential storage, transport encryption and security tests. The CLI currently uses demo credentials directly; do not enter personal passwords into this version.

The directory records announcement timestamps but does not implement heartbeat expiration; service discovery does not imply automatic crash recovery, replication, or high availability. Full integration testing, failure handling and cross-host deployment remain out of scope for this portfolio preparation.

## Academic context, contribution and attribution

- **Student implementation:** Sandra Rodríguez (UCLM).
- **Course:** Distributed Systems, School of Computer Science (ESI), University of Castilla-La Mancha.
- **Starter code, specification and provided infrastructure:** Distributed Systems teaching staff at UCLM-ESI, as credited in the original README (`legacy/README-original.md`).

The student's work covered the three assignment milestones: playback and playlists, authentication and session objects, and asynchronous discovery/directory services. The repository retains the original implementation and does not claim ownership of supplied framework code, tests or interface definitions.

No license granting public redistribution was found in the supplied archive. Keep the source private until the teaching staff or other relevant rights holders authorize publication. Do not add a license covering third-party material without permission. No original soundtrack audio or academic identification file is distributed in this copy.

### Documentation references

- [ZeroC Ice 3.7 — IceBox service configuration](https://archive.zeroc.com/ice/3.7/property-reference/icebox)
- [ZeroC Ice 3.7 — Creating an object adapter](https://archive.zeroc.com/ice/3.7/server-side-features/object-adapters/creating-an-object-adapter)
- [Debian 12 — Ice runtime packages](https://packages.debian.org/bookworm/zeroc-ice-all-runtime)
