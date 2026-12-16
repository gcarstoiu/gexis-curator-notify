# Notifications for gexis-curator

A plugin for [gexis-curator](https://github.com/gcarstoiu/gexis-curator) that sends a
message when a check, matching, applying or putting back finishes. It sends through
[Apprise](https://github.com/caronc/apprise), so one plugin reaches Gotify, ntfy, email,
Telegram and the many other services Apprise supports.

It runs inside the curator's own container, like every plugin of the `python` form: no
container of its own. It is installed from the curator's
[plugin catalogue](https://github.com/gcarstoiu/gexis-curator-plugins), under
**Plugins → Catalogue**.

## Settings

- **Where to send**: one or more Apprise addresses, separated by spaces. For example:
  - Gotify: `gotifys://gotify.example.org/<app token>` (`gotify://` without TLS)
  - ntfy: `ntfys://ntfy.sh/<your topic>`

  Every kind of address, and what each one needs, is in Apprise's own documentation:
  [Apprise wiki](https://github.com/caronc/apprise/wiki). The addresses hold tokens, so
  the curator keeps them as a secret and never shows them in full.
- **After a check**, **After matching**, **After applying or putting back**: which
  finished jobs send a message. Matching's message says how many albums are ready in the
  preview and how many wait for review.

**Send a test message** on the plugin's sheet sends one at once, whatever these say. If a
message can't be sent, the plugin's row says why, without the address.

## Building the package

```sh
PYTHON=<a Python with gexis-curator installed> ./package.sh
```

It writes `out/notify-<version>.tar.gz`: the plugin's own code in `notify/`, and the
libraries `requirements.txt` pins, checked against their checksums, each with its
licence in `LICENSES/`. Requests, urllib3, certifi and PyYAML, which Apprise also needs,
are in the curator's image and are not carried. The curator's packer runs the same check
the catalogue runs, and gives the same bytes from the same files.

The tests run against the built package, with a stand-in for a Gotify server on
127.0.0.1:

```sh
<the same Python> -m pytest tests
```

## Licence

GNU General Public License, version 3 or later ([LICENSE](LICENSE)). The libraries the
package carries keep their own licences ([THIRD-PARTY.md](THIRD-PARTY.md)).
