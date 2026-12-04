# Third-party notices

DODENA's original software is MIT-licensed. Third-party components retain their own licenses. DODENA trademarks and branding are excluded from the software license.

## ZXing for JavaScript (`@zxing/library`)

- Package version in supplied source: 0.23.0 (source snapshot, not an asserted published npm release).
- Upstream: https://github.com/zxing-js/library/tree/1722d0744fb5e8b47aebfbeb2b648e17c95e8595
- Source: user-supplied `library-master.zip`, archive comment identifies the snapshot above.
- License: Apache License 2.0, with additional notices retained in the original [license file](custom_components/dodena_home_inventory/frontend/vendor/ZXING-LICENSE.txt). Upstream copyright headers retained in the bundled modules. No separate upstream NOTICE file was present in the supplied archive.
- Distributed file: `custom_components/dodena_home_inventory/frontend/vendor/zxing.js`.
- DODENA modifications: selected decoding modules transpiled to ES2020/CommonJS and wrapped into a local ES module; `core/Exception.ts` changed to use native `Error` in place of `ts-custom-error`, with the change marked in the generated file. Only EAN/UPC and QR decoding modules and their dependencies are included. No CDN, external runtime loader or camera frame transmission.
- Rebuild: see `tools/build-zxing.cjs` and the upstream source snapshot. TypeScript is a build-time tool, not distributed with the integration.

## Python QR Code (`qrcode`)

- Version: 8.2, installed by Home Assistant from the integration requirements, not vendored.
- Upstream: https://github.com/lincolnloop/python-qrcode
- License: BSD 3-clause-style terms, plus original MIT attribution; see the full [upstream license](licenses/QRCODE-LICENSE.txt), copied from the installed distribution.

## Home Assistant runtime and test tooling

Home Assistant, SQLAlchemy and the recorder's MariaDB driver are supplied by the HA environment; this release does not redistribute them. Node.js, TypeScript, Playwright, Chromium and Pillow are development/test tooling and are not bundled. Their own distribution licenses apply.

Contact: support@dodena.de.
