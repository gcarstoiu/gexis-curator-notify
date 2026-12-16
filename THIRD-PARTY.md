# Third-party components

What the package carries beside the plugin's own code, as pinned in `requirements.txt`.
Each licence is read from the library's wheel metadata and licence file (16 December
2026), and each is compatible with GPL-3.0-or-later.

| Library | Version | Licence | Why |
| --- | --- | --- | --- |
| [Apprise](https://github.com/caronc/apprise) | 2.4.0 | BSD-2-Clause | Sends the messages |
| [requests-oauthlib](https://github.com/requests/requests-oauthlib) | 2.0.0 | ISC (its licence file; the wheel's classifier says BSD) | Needed by Apprise |
| [OAuthLib](https://github.com/oauthlib/oauthlib) | 4.0.1 | BSD-3-Clause | Needed by requests-oauthlib |
| [Click](https://github.com/pallets/click) | 8.5.1 | BSD-3-Clause | Needed by Apprise |
| [Python-Markdown](https://github.com/Python-Markdown/markdown) | 3.11.4 | BSD-3-Clause | Needed by Apprise |

Requests, urllib3, certifi and PyYAML are used from gexis-curator's image, which lists
their licences.
