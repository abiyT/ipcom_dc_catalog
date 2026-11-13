# Vendored static files

Served locally from `/static/`; nothing is loaded from a CDN (PRD: internal network only).
To upgrade one, replace the file, update its row here (version, source, SHA-256) and run the S00 tests.

| File | Version | Source | Licence | SHA-256 |
| --- | --- | --- | --- | --- |
| `vendor/htmx.min.js` | htmx 2.0.11 | github.com/bigskysoftware/htmx, tag v2.0.11, dist/htmx.min.js | 0BSD (vendor/htmx-LICENSE.txt) | `d6fdc75f204e6bdefa99b69bf1e6d4ac69b8a364f77929f45c13476b4000f717` |
| `fonts/InterVariable.woff2` | Inter 4.1 (variable) | github.com/rsms/inter, tag v4.1, docs/font-files/InterVariable.woff2 | OFL 1.1 (fonts/Inter-OFL.txt) | `693b77d4f32ee9b8bfc995589b5fad5e99adf2832738661f5402f9978429a8e3` |
| `fonts/JetBrainsMono-Regular.woff2` | JetBrains Mono 2.304 | github.com/JetBrains/JetBrainsMono, tag v2.304, fonts/webfonts/ | OFL 1.1 (fonts/JetBrainsMono-OFL.txt) | `a9cb1cd82332b23a47e3a1239d25d13c86d16c4220695e34b243effa999f45f2` |
| `fonts/JetBrainsMono-SemiBold.woff2` | JetBrains Mono 2.304 | github.com/JetBrains/JetBrainsMono, tag v2.304, fonts/webfonts/ | OFL 1.1 (fonts/JetBrainsMono-OFL.txt) | `918edad542a1da608fd2ba8daebaff9ac802309103fe760eed465b8b4e47faf1` |
| `fonts/NotoSansEthiopic-Ethiopic-Variable.woff2` | Noto Sans Ethiopic (Fontsource 5.3.0, Ethiopic subset, variable weight) | github.com/fontsource/font-files, commit 5a72889, fonts/variable/noto-sans-ethiopic/files/noto-sans-ethiopic-ethiopic-wght-normal.woff2 | OFL 1.1 (fonts/NotoSansEthiopic-OFL.txt) | `ca2b45a582e89f9bb2a96d955039db5c413eb439b0b73ee56a6c1fd26b15cbe1` |
