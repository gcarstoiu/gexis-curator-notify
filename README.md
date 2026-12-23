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
  finished jobs send a message.

**Send a test message** on the plugin's sheet sends one at once, whatever these say. If a
message can't be sent, the plugin's row says why, without the address.

## What a message holds, and who sees it

- **The words** are the curator's: what was done, the library's name, up to three albums by
  name (by its folder's name, for one without tags), and what waits for you.
- **A picture**, from a curator that sends one: a strip of up to six covers of those
  albums, as one small JPEG (`covers.jpg`).

So the services you set under **Where to send**, and whoever runs them, see the names of
your library and albums, and their covers. No path, file or track name is sent. To keep it
all at home, use a service you run yourself, such as Gotify or your own ntfy server.

Not every service takes pictures. In Apprise 2.4.0, the version this plugin carries, ntfy,
Telegram, Discord, Pushover, email and Matrix do; Gotify and Home Assistant don't, and get
the words alone. With several addresses, each gets what it takes. If a service refuses the
picture, as an ntfy server set up without attachments does, the words are sent again
without it. A service that sends the words before the picture, such as Discord, may then
show the words twice.

## Building the package

```sh
PYTHON=<a Python with gexis-curator installed> ./package.sh
```

It writes `out/notify-<version>.tar.gz`: the plugin's own code in `notify/`, and the
libraries `requirements.txt` pins, checked against their checksums, each with its
licence in `LICENSES/`. Requests, urllib3, certifi and PyYAML, which Apprise also needs,
are in the curator's image and are not carried. The curator's packer runs the same check
the catalogue runs, and gives the same bytes from the same files.

The tests run against the built package, with stand-ins for a Gotify and an ntfy server
on 127.0.0.1:

```sh
<the same Python> -m pytest tests
```

## Licence

GNU General Public License, version 3 or later ([LICENSE](LICENSE)). The libraries the
package carries keep their own licences ([THIRD-PARTY.md](THIRD-PARTY.md)).
