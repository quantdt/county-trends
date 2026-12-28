# Software Bill of Materials — County Profile

Document 7 of the documentation set (Specification section 11).

Version 2.0 · 28 December 2026 · Owner: Application engineer · Quantitative Data Technologies, LLC

## How a tool makes this file

**A tool makes this document. Do not change it by hand.**

```
python tools/generate_sbom.py
```

Specification section 11 tells the team to make the SBOM from the build. Two generators do the work, one for each ecosystem. The CycloneDX 1.6 output for machines is [`sbom.json`](sbom.json). This file has the same content in a form that a person can read.

| Generator | Version | Ecosystem |
| --- | --- | --- |
| `cyclonedx-bom` | 7.3.1 | Python |
| `@cyclonedx/cyclonedx-npm` | 6.0.1 | Node.js |

The **SBOM** workflow also makes a CycloneDX SBOM of the repository at each push to `main`.

## What "ships" means

An SBOM tells what is in the delivered product. A list that put the build tools together with the delivered components would show more than the deployed site has. For this reason, each component has a mark:

- **Ships:** The component is in the deployed site. This is each Python runtime dependency, and USWDS. The build copies the compiled CSS and JavaScript of USWDS into `app/static`.
- **Build:** The team uses the component to make or check the application. It is not deployed. Examples are the test runner and the USWDS compiler.

The tool scans the Python components in a temporary environment that holds only the runtime dependencies. For this reason, a development tool cannot get into the list of delivered components by accident.

## Components that ship (25)

| Component | Version | License | Ecosystem |
| --- | --- | --- | --- |
| `@uswds/uswds` | 3.13.0 | SEE LICENSE IN LICENSE.md | npm |
| `alembic` | 1.19.1 | MIT | PyPI |
| `anyio` | 4.16.0 | MIT | PyPI |
| `blinker` | 1.9.0 | MIT | PyPI |
| `certifi` | 2026.11.20 | MPL-2.0, License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0) | PyPI |
| `click` | 8.5.1 | BSD-3-Clause | PyPI |
| `Flask` | 3.1.3 | BSD-3-Clause | PyPI |
| `Frozen-Flask` | 1.0.2 | License :: OSI Approved :: BSD License | PyPI |
| `greenlet` | 3.5.6 | MIT AND PSF-2.0 | PyPI |
| `h11` | 0.16.0 | MIT | PyPI |
| `httpcore` | 1.0.9 | BSD-3-Clause | PyPI |
| `httpx` | 0.28.1 | BSD-3-Clause, License :: OSI Approved :: BSD License | PyPI |
| `idna` | 3.22 | BSD-3-Clause | PyPI |
| `itsdangerous` | 2.2.0 | License :: OSI Approved :: BSD License | PyPI |
| `Jinja2` | 3.1.6 | License :: OSI Approved :: BSD License | PyPI |
| `Mako` | 1.4.3 | MIT | PyPI |
| `MarkupSafe` | 3.0.4 | BSD-3-Clause | PyPI |
| `psycopg` | 3.3.4 | LGPL-3.0-only | PyPI |
| `psycopg-binary` | 3.3.4 | LGPL-3.0-only | PyPI |
| `python-dotenv` | 1.2.3 | BSD-3-Clause | PyPI |
| `SQLAlchemy` | 2.0.52 | MIT | PyPI |
| `truststore` | 0.10.4 | MIT | PyPI |
| `typing_extensions` | 4.16.0 | PSF-2.0 | PyPI |
| `tzdata` | 2026.6 | Apache-2.0 | PyPI |
| `Werkzeug` | 3.1.9 | BSD-3-Clause | PyPI |

## Components only for the build and the tests (403)

These components are in the repository, but they are not in the deployed site.

| Component | Version | License | Ecosystem |
| --- | --- | --- | --- |
| `@bufbuild/protobuf` | 2.14.0 | (Apache-2.0 AND BSD-3-Clause) | npm |
| `@cyclonedx/cyclonedx-library` | 10.1.1 | Apache-2.0 | npm |
| `@cyclonedx/cyclonedx-npm` | 6.0.1 | Apache-2.0 | npm |
| `@gulpjs/messages` | 1.1.0 | MIT | npm |
| `@gulpjs/to-absolute-glob` | 4.0.0 | MIT | npm |
| `@isaacs/cliui` | 8.0.2 | ISC | npm |
| `@isaacs/fs-minipass` | 4.0.1 | ISC | npm |
| `@lit-labs/ssr-dom-shim` | 1.6.0 | BSD-3-Clause | npm |
| `@lit/reactive-element` | 2.1.2 | BSD-3-Clause | npm |
| `@npmcli/agent` | 3.0.0 | ISC | npm |
| `@npmcli/fs` | 4.0.0 | ISC | npm |
| `@oozcitak/dom` | 2.0.2 | MIT | npm |
| `@oozcitak/infra` | 2.0.2 | MIT | npm |
| `@oozcitak/url` | 3.0.0 | MIT | npm |
| `@oozcitak/util` | 10.0.0 | MIT | npm |
| `@pkgjs/parseargs` | 0.11.0 | MIT | npm |
| `@types/expect` | 1.20.4 | MIT | npm |
| `@types/node` | 26.2.0 | MIT | npm |
| `@types/trusted-types` | 2.0.7 | MIT | npm |
| `@types/vinyl` | 2.0.12 | MIT | npm |
| `@uswds/compile` | 1.3.2 | SEE LICENSE IN LICENSE.md | npm |
| `abbrev` | 3.0.1 | ISC | npm |
| `agent-base` | 7.1.4 | MIT | npm |
| `ajv` | 8.20.0 | MIT | npm |
| `ajv-formats` | 3.0.1 | MIT | npm |
| `ajv-formats-draft2019` | 1.6.1 | MIT | npm |
| `ansi-colors` | 1.1.0 | MIT | npm |
| `ansi-gray` | 0.1.1 | MIT | npm |
| `ansi-regex` | 5.0.1 | MIT | npm |
| `ansi-regex` | 6.3.0 | MIT | npm |
| `ansi-styles` | 4.3.0 | MIT | npm |
| `ansi-styles` | 6.2.3 | MIT | npm |
| `ansi-wrap` | 0.1.0 | not declared | npm |
| `anymatch` | 3.1.3 | ISC | npm |
| `argparse` | 2.0.1 | Python-2.0 | npm |
| `arr-diff` | 4.0.0 | MIT | npm |
| `arr-union` | 3.1.0 | MIT | npm |
| `array-each` | 1.0.1 | MIT | npm |
| `array-slice` | 1.1.0 | MIT | npm |
| `assign-symbols` | 1.0.0 | MIT | npm |
| `async-done` | 2.0.0 | MIT | npm |
| `async-settle` | 2.0.0 | MIT | npm |
| `autoprefixer` | 10.4.27 | MIT | npm |
| `b4a` | 1.8.1 | Apache-2.0 | npm |
| `bach` | 2.0.1 | MIT | npm |
| `balanced-match` | 1.0.2 | MIT | npm |
| `bare-events` | 2.9.1 | Apache-2.0 | npm |
| `base64-js` | 1.5.1 | MIT | npm |
| `baseline-browser-mapping` | 2.11.14 | Apache-2.0 | npm |
| `binary-extensions` | 2.3.0 | MIT | npm |
| `binaryextensions` | 2.3.0 | MIT | npm |
| `bindings` | 1.5.0 | MIT | npm |
| `bl` | 4.1.0 | MIT | npm |
| `bl` | 5.1.0 | MIT | npm |
| `boolbase` | 1.0.0 | ISC | npm |
| `brace-expansion` | 2.1.4 | MIT | npm |
| `braces` | 3.0.3 | MIT | npm |
| `browserslist` | 4.28.8 | MIT | npm |
| `buffer` | 5.7.1 | MIT | npm |
| `buffer` | 6.0.3 | MIT | npm |
| `cacache` | 19.0.1 | ISC | npm |
| `caniuse-lite` | 1.0.30001809 | CC-BY-4.0 | npm |
| `chalk` | 4.1.2 | MIT | npm |
| `cheerio` | 1.2.0 | MIT | npm |
| `cheerio-select` | 2.1.0 | BSD-2-Clause | npm |
| `chokidar` | 3.6.0 | MIT | npm |
| `chownr` | 3.0.0 | BlueOak-1.0.0 | npm |
| `chownr` | 1.1.4 | ISC | npm |
| `cliui` | 7.0.4 | ISC | npm |
| `clone` | 2.1.2 | MIT | npm |
| `clone-buffer` | 1.0.0 | MIT | npm |
| `clone-stats` | 1.0.0 | MIT | npm |
| `cloneable-readable` | 1.1.3 | MIT | npm |
| `color-convert` | 2.0.1 | MIT | npm |
| `color-name` | 1.1.4 | MIT | npm |
| `color-support` | 1.1.3 | ISC | npm |
| `colorjs.io` | 0.5.2 | MIT | npm |
| `commander` | 14.0.3 | MIT | npm |
| `commander` | 2.20.3 | MIT | npm |
| `convert-source-map` | 2.0.0 | MIT | npm |
| `copy-props` | 4.0.0 | MIT | npm |
| `core-util-is` | 1.0.3 | MIT | npm |
| `cross-spawn` | 7.0.6 | MIT | npm |
| `css-select` | 5.2.2 | BSD-2-Clause | npm |
| `css-tree` | 2.2.1 | MIT | npm |
| `css-what` | 6.2.2 | BSD-2-Clause | npm |
| `csso` | 5.0.5 | MIT | npm |
| `debug` | 4.4.3 | MIT | npm |
| `decompress-response` | 6.0.0 | MIT | npm |
| `deep-extend` | 0.6.0 | MIT, MIT | npm |
| `detect-file` | 1.0.0 | MIT | npm |
| `detect-libc` | 2.1.2 | Apache-2.0 | npm |
| `discontinuous-range` | 1.0.0 | MIT | npm |
| `dom-serializer` | 2.0.0 | MIT | npm |
| `domelementtype` | 2.3.0 | BSD-2-Clause | npm |
| `domhandler` | 5.0.3 | BSD-2-Clause | npm |
| `domutils` | 3.2.2 | BSD-2-Clause | npm |
| `each-props` | 3.0.0 | MIT | npm |
| `eastasianwidth` | 0.2.0 | MIT | npm |
| `electron-to-chromium` | 1.5.407 | ISC | npm |
| `element-closest` | 2.0.2 | CC0-1.0 | npm |
| `emoji-regex` | 8.0.0 | MIT | npm |
| `emoji-regex` | 9.2.2 | MIT | npm |
| `encoding` | 0.1.13 | MIT | npm |
| `encoding-sniffer` | 0.2.1 | MIT | npm |
| `end-of-stream` | 1.4.5 | MIT | npm |
| `entities` | 4.5.0 | BSD-2-Clause | npm |
| `entities` | 7.0.1 | BSD-2-Clause | npm |
| `entities` | 6.0.1 | BSD-2-Clause | npm |
| `env-paths` | 2.2.1 | MIT | npm |
| `err-code` | 2.0.3 | MIT | npm |
| `es-errors` | 1.3.0 | MIT | npm |
| `escalade` | 3.2.0 | MIT | npm |
| `escape-string-regexp` | 1.0.5 | MIT | npm |
| `events-universal` | 1.0.1 | Apache-2.0 | npm |
| `expand-template` | 2.0.3 | (MIT OR WTFPL) | npm |
| `expand-tilde` | 2.0.2 | MIT | npm |
| `exponential-backoff` | 3.1.3 | Apache-2.0 | npm |
| `extend` | 3.0.2 | MIT | npm |
| `extend-shallow` | 3.0.2 | MIT | npm |
| `fancy-log` | 1.3.3 | MIT | npm |
| `fast-deep-equal` | 3.1.3 | MIT | npm |
| `fast-fifo` | 1.3.2 | MIT | npm |
| `fast-levenshtein` | 3.0.0 | MIT | npm |
| `fast-uri` | 3.1.5 | BSD-3-Clause | npm |
| `fastest-levenshtein` | 1.0.16 | MIT | npm |
| `fastq` | 1.20.1 | ISC | npm |
| `fdir` | 6.5.0 | MIT | npm |
| `file-uri-to-path` | 1.0.0 | MIT | npm |
| `fill-range` | 7.1.1 | MIT | npm |
| `findup-sync` | 5.0.0 | MIT | npm |
| `fined` | 2.0.0 | MIT | npm |
| `flagged-respawn` | 2.0.0 | MIT | npm |
| `for-in` | 1.0.2 | MIT | npm |
| `for-own` | 1.0.0 | MIT | npm |
| `foreground-child` | 3.3.1 | ISC | npm |
| `fraction.js` | 5.3.4 | MIT | npm |
| `fs-constants` | 1.0.0 | MIT | npm |
| `fs-minipass` | 3.0.3 | ISC | npm |
| `fs-mkdirp-stream` | 2.0.1 | MIT | npm |
| `function-bind` | 1.1.2 | MIT | npm |
| `get-caller-file` | 2.0.5 | ISC | npm |
| `github-from-package` | 0.0.0 | MIT | npm |
| `glob` | 10.5.0 | ISC | npm |
| `glob-parent` | 5.1.2 | ISC | npm |
| `glob-parent` | 6.0.2 | ISC | npm |
| `glob-stream` | 8.0.3 | MIT | npm |
| `glob-watcher` | 6.0.0 | MIT | npm |
| `global-modules` | 1.0.0 | MIT | npm |
| `global-prefix` | 1.0.2 | MIT | npm |
| `glogg` | 2.2.0 | MIT | npm |
| `graceful-fs` | 4.2.11 | ISC | npm |
| `gulp` | 5.0.1 | MIT | npm |
| `gulp-cli` | 3.1.0 | MIT | npm |
| `gulp-postcss` | 9.0.1 | MIT | npm |
| `gulp-rename` | 2.1.0 | MIT | npm |
| `gulp-replace` | 1.1.4 | MIT | npm |
| `gulp-sass` | 5.1.0 | MIT | npm |
| `gulp-svgstore` | 9.0.0 | MIT | npm |
| `gulplog` | 2.2.0 | MIT | npm |
| `has-flag` | 4.0.0 | MIT | npm |
| `hasown` | 2.0.4 | MIT | npm |
| `homedir-polyfill` | 1.0.3 | MIT | npm |
| `hosted-git-info` | 9.0.3 | ISC | npm |
| `htmlparser2` | 10.1.0 | MIT | npm |
| `http-cache-semantics` | 4.2.0 | BSD-2-Clause | npm |
| `http-proxy-agent` | 7.0.2 | MIT | npm |
| `https-proxy-agent` | 7.0.6 | MIT | npm |
| `iconv-lite` | 0.6.3 | MIT | npm |
| `ieee754` | 1.2.1 | BSD-3-Clause | npm |
| `immutable` | 5.1.9 | MIT | npm |
| `imurmurhash` | 0.1.4 | MIT | npm |
| `inherits` | 2.0.4 | ISC | npm |
| `ini` | 1.3.8 | ISC | npm |
| `interpret` | 3.1.1 | MIT | npm |
| `ip-address` | 10.5.0 | MIT | npm |
| `is-absolute` | 1.0.0 | MIT | npm |
| `is-binary-path` | 2.1.0 | MIT | npm |
| `is-core-module` | 2.16.2 | MIT | npm |
| `is-extendable` | 1.0.1 | MIT | npm |
| `is-extglob` | 2.1.1 | MIT | npm |
| `is-fullwidth-code-point` | 3.0.0 | MIT | npm |
| `is-glob` | 4.0.3 | MIT | npm |
| `is-negated-glob` | 1.0.0 | MIT | npm |
| `is-number` | 7.0.0 | MIT | npm |
| `is-plain-object` | 5.0.0 | MIT | npm |
| `is-plain-object` | 2.0.4 | MIT | npm |
| `is-relative` | 1.0.0 | MIT | npm |
| `is-unc-path` | 1.0.0 | MIT | npm |
| `is-valid-glob` | 1.0.0 | MIT | npm |
| `is-windows` | 1.0.2 | MIT | npm |
| `isarray` | 1.0.0 | MIT | npm |
| `isexe` | 3.1.5 | BlueOak-1.0.0 | npm |
| `isexe` | 2.0.0 | ISC | npm |
| `isobject` | 3.0.1 | MIT | npm |
| `istextorbinary` | 3.3.0 | MIT | npm |
| `jackspeak` | 3.4.3 | BlueOak-1.0.0 | npm |
| `js-yaml` | 4.3.1 | MIT | npm |
| `json-schema-traverse` | 1.0.0 | MIT | npm |
| `keyboardevent-key-polyfill` | 1.1.0 | CC0-1.0 | npm |
| `last-run` | 2.0.0 | MIT | npm |
| `lead` | 4.0.0 | MIT | npm |
| `libxmljs2` | 0.37.0 | MIT | npm |
| `liftoff` | 5.0.1 | MIT | npm |
| `lilconfig` | 2.1.0 | MIT | npm |
| `lit` | 3.3.3 | BSD-3-Clause | npm |
| `lit-element` | 4.2.2 | BSD-3-Clause | npm |
| `lit-html` | 3.3.3 | BSD-3-Clause | npm |
| `lodash.clonedeep` | 4.5.0 | MIT | npm |
| `lru-cache` | 11.5.2 | BlueOak-1.0.0 | npm |
| `lru-cache` | 10.4.3 | ISC | npm |
| `lru-cache` | 10.4.3 | ISC | npm |
| `lru-cache` | 10.4.3 | ISC | npm |
| `make-fetch-happen` | 14.0.3 | ISC | npm |
| `map-cache` | 0.2.2 | MIT | npm |
| `matches-selector` | 1.2.0 | MIT | npm |
| `mdn-data` | 2.0.28 | CC0-1.0 | npm |
| `micromatch` | 4.0.8 | MIT | npm |
| `mimic-response` | 3.1.0 | MIT | npm |
| `minimatch` | 9.0.9 | ISC | npm |
| `minimist` | 1.2.8 | MIT | npm |
| `minipass` | 7.1.3 | BlueOak-1.0.0 | npm |
| `minipass` | 3.3.6 | ISC | npm |
| `minipass` | 3.3.6 | ISC | npm |
| `minipass` | 3.3.6 | ISC | npm |
| `minipass-collect` | 2.0.1 | ISC | npm |
| `minipass-fetch` | 4.0.1 | MIT | npm |
| `minipass-flush` | 1.0.7 | BlueOak-1.0.0 | npm |
| `minipass-pipeline` | 1.2.4 | ISC | npm |
| `minipass-sized` | 1.0.3 | ISC | npm |
| `minizlib` | 3.1.0 | MIT | npm |
| `mkdirp-classic` | 0.5.3 | MIT | npm |
| `moo` | 0.5.3 | BSD-3-Clause | npm |
| `ms` | 2.1.3 | MIT | npm |
| `mute-stdout` | 2.0.0 | MIT | npm |
| `nan` | 2.22.2 | MIT | npm |
| `nanoid` | 3.3.18 | MIT | npm |
| `napi-build-utils` | 2.0.0 | MIT | npm |
| `nearley` | 2.20.1 | MIT | npm |
| `negotiator` | 1.0.0 | MIT | npm |
| `node-abi` | 3.94.0 | MIT | npm |
| `node-gyp` | 11.5.0 | MIT | npm |
| `node-releases` | 2.0.53 | MIT | npm |
| `nopt` | 8.1.0 | ISC | npm |
| `normalize-package-data` | 8.0.0 | BSD-2-Clause | npm |
| `normalize-path` | 3.0.0 | MIT | npm |
| `now-and-later` | 3.0.0 | MIT | npm |
| `nth-check` | 2.1.1 | BSD-2-Clause | npm |
| `object-assign` | 4.1.1 | MIT | npm |
| `object.defaults` | 1.1.0 | MIT | npm |
| `object.pick` | 1.3.0 | MIT | npm |
| `once` | 1.4.0 | ISC | npm |
| `p-map` | 7.0.6 | MIT | npm |
| `package-json-from-dist` | 1.0.1 | BlueOak-1.0.0 | npm |
| `packageurl-js` | 2.0.1 | MIT | npm |
| `parse-filepath` | 1.0.2 | MIT | npm |
| `parse-node-version` | 1.0.1 | MIT | npm |
| `parse-passwd` | 1.0.0 | MIT | npm |
| `parse5` | 7.3.0 | MIT | npm |
| `parse5-htmlparser2-tree-adapter` | 7.1.0 | MIT | npm |
| `parse5-parser-stream` | 7.1.2 | MIT | npm |
| `path-key` | 3.1.1 | MIT | npm |
| `path-parse` | 1.0.7 | MIT | npm |
| `path-root` | 0.1.1 | MIT | npm |
| `path-root-regex` | 0.1.2 | MIT | npm |
| `path-scurry` | 1.11.1 | BlueOak-1.0.0 | npm |
| `picocolors` | 1.1.1 | ISC | npm |
| `picomatch` | 4.0.5 | MIT | npm |
| `picomatch` | 2.3.2 | MIT | npm |
| `plugin-error` | 1.0.1 | MIT | npm |
| `postcss` | 8.5.8 | MIT | npm |
| `postcss-csso` | 6.0.1 | MIT | npm |
| `postcss-load-config` | 3.1.4 | MIT | npm |
| `postcss-value-parser` | 4.2.0 | MIT | npm |
| `prebuild-install` | 7.1.3 | MIT | npm |
| `proc-log` | 5.0.0 | ISC | npm |
| `process-nextick-args` | 2.0.1 | MIT | npm |
| `promise-retry` | 2.0.1 | MIT | npm |
| `pump` | 3.0.4 | MIT | npm |
| `punycode` | 2.3.1 | MIT | npm |
| `railroad-diagrams` | 1.0.0 | CC0-1.0 | npm |
| `randexp` | 0.4.6 | MIT | npm |
| `rc` | 1.2.8 | (BSD-2-Clause OR MIT OR Apache-2.0) | npm |
| `readable-stream` | 2.3.8 | MIT | npm |
| `readable-stream` | 3.6.2 | MIT | npm |
| `readable-stream` | 3.6.2 | MIT | npm |
| `readdirp` | 3.6.0 | MIT | npm |
| `receptor` | 1.0.0 | CC0-1.0 | npm |
| `rechoir` | 0.8.0 | MIT | npm |
| `remove-trailing-separator` | 1.1.0 | ISC | npm |
| `replace-ext` | 2.0.0 | MIT | npm |
| `replace-ext` | 1.0.1 | MIT | npm |
| `replace-homedir` | 2.0.0 | MIT | npm |
| `replacestream` | 4.0.3 | BSD-3-Clause | npm |
| `require-directory` | 2.1.1 | MIT | npm |
| `require-from-string` | 2.0.2 | MIT | npm |
| `resolve` | 1.22.12 | MIT | npm |
| `resolve-dir` | 1.0.1 | MIT | npm |
| `resolve-options` | 2.0.0 | MIT | npm |
| `ret` | 0.1.15 | MIT | npm |
| `retry` | 0.12.0 | MIT | npm |
| `reusify` | 1.1.0 | MIT | npm |
| `rxjs` | 7.8.2 | Apache-2.0 | npm |
| `safe-buffer` | 5.1.2 | MIT | npm |
| `safer-buffer` | 2.1.2 | MIT | npm |
| `sass-embedded` | 1.98.0 | MIT | npm |
| `sass-embedded-win32-x64` | 1.98.0 | MIT | npm |
| `schemes` | 1.4.0 | MIT | npm |
| `semver` | 7.8.5 | ISC | npm |
| `semver` | 7.8.5 | ISC | npm |
| `semver` | 7.8.5 | ISC | npm |
| `semver` | 6.3.1 | ISC | npm |
| `semver` | 7.8.5 | ISC | npm |
| `semver-greatest-satisfied-range` | 2.0.0 | MIT | npm |
| `shebang-command` | 2.0.0 | MIT | npm |
| `shebang-regex` | 3.0.0 | MIT | npm |
| `signal-exit` | 4.1.0 | ISC | npm |
| `simple-concat` | 1.0.1 | MIT | npm |
| `simple-get` | 4.0.1 | MIT | npm |
| `smart-buffer` | 4.2.0 | MIT | npm |
| `smtp-address-parser` | 1.1.0 | MIT | npm |
| `socks` | 2.8.9 | MIT | npm |
| `socks-proxy-agent` | 8.0.5 | MIT | npm |
| `source-map` | 0.5.7 | BSD-3-Clause | npm |
| `source-map-js` | 1.2.1 | BSD-3-Clause | npm |
| `sparkles` | 2.1.0 | MIT | npm |
| `spdx-correct` | 3.2.0 | Apache-2.0 | npm |
| `spdx-exceptions` | 2.5.0 | CC-BY-3.0 | npm |
| `spdx-expression-parse` | 4.0.0 | MIT | npm |
| `spdx-expression-parse` | 3.0.1 | MIT | npm |
| `spdx-expression-parse` | 3.0.1 | MIT | npm |
| `spdx-license-ids` | 3.0.23 | CC0-1.0 | npm |
| `ssri` | 12.0.0 | ISC | npm |
| `stream-composer` | 1.0.2 | MIT | npm |
| `stream-exhaust` | 1.0.2 | MIT | npm |
| `streamx` | 2.28.0 | MIT | npm |
| `string-width` | 4.2.3 | MIT | npm |
| `string-width` | 4.2.3 | MIT | npm |
| `string-width` | 5.1.2 | MIT | npm |
| `string_decoder` | 1.1.1 | MIT | npm |
| `strip-ansi` | 6.0.1 | MIT | npm |
| `strip-ansi` | 6.0.1 | MIT | npm |
| `strip-ansi` | 7.2.0 | MIT | npm |
| `strip-json-comments` | 2.0.1 | MIT | npm |
| `supports-color` | 8.1.1 | MIT | npm |
| `supports-color` | 7.2.0 | MIT | npm |
| `supports-preserve-symlinks-flag` | 1.0.0 | MIT | npm |
| `sver` | 1.8.4 | MIT | npm |
| `sync-child-process` | 1.0.2 | MIT | npm |
| `sync-message-port` | 1.2.0 | MIT | npm |
| `tar` | 7.5.22 | BlueOak-1.0.0 | npm |
| `tar-fs` | 2.1.5 | MIT | npm |
| `tar-stream` | 2.2.0 | MIT | npm |
| `teex` | 1.0.1 | MIT | npm |
| `text-decoder` | 1.2.7 | Apache-2.0 | npm |
| `textextensions` | 3.3.0 | MIT | npm |
| `time-stamp` | 1.1.0 | MIT | npm |
| `tinyglobby` | 0.2.17 | MIT | npm |
| `to-regex-range` | 5.0.1 | MIT | npm |
| `to-through` | 3.0.0 | MIT | npm |
| `tslib` | 2.8.1 | 0BSD | npm |
| `tunnel-agent` | 0.6.0 | Apache-2.0 | npm |
| `unc-path-regex` | 0.1.2 | MIT | npm |
| `undertaker` | 2.0.0 | MIT | npm |
| `undertaker-registry` | 2.0.0 | MIT | npm |
| `undici` | 7.29.0 | MIT | npm |
| `undici-types` | 8.3.0 | MIT | npm |
| `unique-filename` | 4.0.0 | ISC | npm |
| `unique-slug` | 5.0.0 | ISC | npm |
| `update-browserslist-db` | 1.3.1 | MIT | npm |
| `uri-js` | 4.4.1 | BSD-2-Clause | npm |
| `util-deprecate` | 1.0.2 | MIT | npm |
| `v8flags` | 4.0.1 | MIT | npm |
| `validate-npm-package-license` | 3.0.4 | Apache-2.0 | npm |
| `value-or-function` | 4.0.0 | MIT | npm |
| `varint` | 6.0.0 | MIT | npm |
| `vinyl` | 2.2.1 | MIT | npm |
| `vinyl` | 3.0.1 | MIT | npm |
| `vinyl` | 3.0.1 | MIT | npm |
| `vinyl` | 3.0.1 | MIT | npm |
| `vinyl-contents` | 2.0.0 | MIT | npm |
| `vinyl-fs` | 4.0.2 | MIT | npm |
| `vinyl-sourcemap` | 2.0.0 | MIT | npm |
| `vinyl-sourcemaps-apply` | 0.2.1 | ISC | npm |
| `whatwg-encoding` | 3.1.1 | MIT | npm |
| `whatwg-mimetype` | 4.0.0 | MIT | npm |
| `which` | 5.0.0 | ISC | npm |
| `which` | 2.0.2 | ISC | npm |
| `which` | 1.3.1 | ISC | npm |
| `wrap-ansi` | 7.0.0 | MIT | npm |
| `wrap-ansi` | 7.0.0 | MIT | npm |
| `wrap-ansi` | 8.1.0 | MIT | npm |
| `wrappy` | 1.0.2 | ISC | npm |
| `xmlbuilder2` | 4.0.3 | MIT | npm |
| `y18n` | 5.0.8 | ISC | npm |
| `yallist` | 5.0.0 | BlueOak-1.0.0 | npm |
| `yallist` | 4.0.0 | ISC | npm |
| `yallist` | 4.0.0 | ISC | npm |
| `yallist` | 4.0.0 | ISC | npm |
| `yaml` | 1.10.3 | ISC | npm |
| `yargs` | 16.2.2 | MIT | npm |
| `yargs-parser` | 22.0.0 | ISC | npm |
| `yargs-parser` | 20.2.9 | ISC | npm |

## Notes

- QDT removed `pandas` on 16 August 2026, because no code imported it. The only CSV source is read with `csv.DictReader` from the standard library. The removal took `pandas`, `numpy` and three transitive packages, approximately 95 MB, out of this list.
- `truststore` is a runtime dependency. Without it, a developer computer with antivirus software that examines TLS traffic cannot connect to the federal APIs.
- QDT removed `pa11y-ci`, `@axe-core/cli` and `chromedriver` on 28 December 2026. The reusable workflow of the template installs pa11y-ci for each check, so these packages are not in the repository now.
- `Frozen-Flask` ships since 28 December 2026. It writes the static site.

## Version history

| Version | Date | Change |
| --- | --- | --- |
| 1.0 | 16 August 2026 | First issue (WP-10) |
| 2.0 | 28 December 2026 | Static site, the scanners removed, written in STE |
