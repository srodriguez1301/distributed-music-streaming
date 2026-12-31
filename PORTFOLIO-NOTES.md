# Portfolio preparation notes

## What changed

- Replaced the main README with an English portfolio overview, Mermaid architecture diagram, local setup and caveats.
- Preserved the original Python implementations, Slice files and Python test sources. Moved the extensionless v2 auxiliary Python script to `legacy/media_control_v2.py`, the original launcher to `legacy/run-v1.sh`, and the original README to `legacy/README-original.md` without modifying their contents.
- Removed the academic `STUDENT` identifier and the original `users.json`. Added a synthetic example account which matches the original client's public demo credentials. Local runtime credentials are ignored.
- Removed course soundtrack playlist metadata and the MP3 test fixtures from the portfolio copy. Replaced the original Makefile's media download recipe with local silence generation; supplied a neutral playlist.
- Revised endpoint/identity configuration, added a local IceBox/IceStorm configuration, and supplied a small opt-in patch rather than altering the original Python files.
- Expanded the ignore rules. No license was added because permission to redistribute the course files is not established.

## Before publishing

1. Obtain permission to publish the student solution, starter material, interfaces and any tests supplied by UCLM. If permission does not cover all files, remove those files or publish only an original project summary and architecture diagram.
2. Keep the repository private until that permission is obtained. Check all staged files (including hidden files) before pushing. Never publish the original ZIP, academic identity file, real user records, or audio without appropriate rights.
3. Run the demonstration on Linux with Ice 3.7 and GStreamer. The old tests require a v3 migration and locally generated or authorized fixtures.
4. Only after testing and publication permission, make the project public and add its URL to the portfolio and CV. No GitHub operation was performed during this preparation.

## Checks performed during preparation

- Original Python and Slice content compared byte-for-byte with the supplied archive.
- Parsed all Python files using Python's AST parser; syntax passed (this does not test imports or actual execution).
- Checked that the optional patch applies against original source.
- Ran `make demo` with FFmpeg: created synthetic silent audio and a local demo user file successfully; generated files removed from the final package.
- Verified that the demo account hash matches its explicitly public demo password.
- Verified ignore rules for the academic identifier, runtime user file, local media, original test audio and IceStorm database.
- Manually reviewed configuration, credential-related references and file inventory; not a comprehensive or certified security audit.
- Full application execution and automated tests not run because Ice 3.7 and the required runtime are unavailable here.
