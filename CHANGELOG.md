# Changelog

Notable changes to Envelope Studio are recorded here.

## 0.9.0-rc.1

- Centralized document validation for saves and loads, including duplicate IDs and resource limits.
- Migrated artwork organization metadata to SQLite, with a one-time import of the previous JSON index.
- Kept valid artwork imports available when updating library organization metadata fails.
- Added centralized version metadata, Windows executable version details, and a repeatable Windows release workflow.
- Added the MIT project license and third-party licensing notices.
- Reduced the packaged Qt components and publish matching Qt/PySide/Shiboken source archives with release assets.
