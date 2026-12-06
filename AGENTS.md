# AeroCalculator agent instructions

## Scope and writing

- Preserve the [software requirements](docs/software_requirements.md). Check the applicable permanent requirement ID before changing behavior. Update the requirement in the same change when the intended behavior changes.
- Keep unrelated cleanup out of bug fixes. Keep UI redesigns out of infrastructure work. Keep Android on B4A unless the task explicitly requests a migration.
- Use `AeroCalculator.b4a` as the Android entry point and `web/` for the TypeScript/Vite client. Use Python in `tools/` for independent verification and repository tooling.
- Keep new Android calculation code in pure B4A modules. Normalize inputs to SI before calculation and convert results for display. Keep controls, preferences, files, and Android APIs outside the calculation core.
- Use technical English for code comments, tests, documentation, commit messages, and UI copy. Follow the [writing rules](.agents/skills/writing-rules/SKILL.md) and keep the [Claude mirror](.claude/skills/writing-rules/SKILL.md) identical.
- For changes to a cross-repository interface, integration, configuration, or deployment, find the owner in the [README](README.md). Read the other repository's README and AGENTS.md, verify the contract on both sides, and confirm ownership before copying or moving code or configuration.

## Workflow

1. Reproduce each logic defect and add a regression test before fixing it. Treat layout-only changes as exempt from the regression-test requirement. Add or update an independent reference case for physics changes.
2. Make the smallest change that resolves the issue. Run focused tests during development.
3. Update the affected documentation when behavior, assumptions, conventions, dependencies, or limits change.
4. Run `python tests/run_all_tests.py`, `python tools/check_repo.py --strict-warnings`, and `python tools/source_inventory.py` from the repository root.
5. Review the final diff. Before reporting completion, verify that the change works through the normal application flow, the documentation matches the behavior, and all required checks pass.

## Numerical changes

- Cite an independent reference or derivation and specify a tolerance for changes to equations, constants, correlations, atmosphere layers, compressibility, units, signs, or coordinate conventions.
- Resolve conflicting evidence in this order. Use accepted physical or mathematical references first, then documented requirements, analytical invariants, validated prior results, and characterization snapshots.
- Keep independent values in `tests/data/reference_cases.json` and characterization cases in `tests/data/characterization_cases.json`. Require evidence for every change to an expected value. Inspect the numerical diff and explain each intentional change.
- Accept Android GPS geometric altitude only from a valid native MSL fix or a matching receiver NMEA GGA fix. Block GPS-altitude calculations without a valid MSL fix and preserve manual geometric altitude. Follow `SE-4` and the [GPS datum reference](docs/calculations.md).

## Platform verification

- Require passing quick checks for each affected platform. Leave `AEROCALC_FULL_VISUAL_AUDIT` unset or set it to `0` for routine verification.
- For web changes, follow the [web setup](web/README.md) and run `npm test`, `npm run build`, and `npm run test:e2e` from `web/`. Use the [Web workflow](.github/workflows/web.yml) for CI.
- For Android changes, use the [android-build-smoke workflow](.github/workflows/android-build-smoke.yml) for compilation, emulator health, navigation, layout bounds, and feature checks. Cover all calculator choices and units even when quick mode uses fewer viewports. For local builds, follow the [dependency setup](docs/dependencies.md) and use [the B4A wrapper](tools/b4a_build.ps1).
- Run a full visual audit when requested, for substantial UI changes, before a visual release review, or when quick checks cannot explain a rendering issue. Set `AEROCALC_FULL_VISUAL_AUDIT=1` locally, dispatch either workflow with `full_visual_audit=true`, or opt in on push with `[visual-audit]` in the head commit message.
- Find the active viewport and screenshot coverage in [Android input-matrix tests](tools/android_input_matrix_test.py) and [web visual tests](web/e2e/visual_audit.spec.ts). Reserve bulk screenshot capture for full mode. Inspect full-audit screenshots for clipping, wrapping, alignment, spacing, inconsistent labels, modal layout, and Android/web parity before signing off.
- When using `adb input`, swipe inside the target scroll container and verify that the expected text appears. Check the resulting screen after a display-size change because older emulator images can drop input events.

## UI

- Keep calculator interactions, layouts, bottom sheets, options, and long-press technical help consistent across Android and web.
- Keep buttons at least 40 dp on Android and 44 px on web. Preserve touch padding and full glyph visibility, including descenders, subscripts, and units.
- Follow [units and conventions](docs/units_and_conventions.md) for units and signs. For UI labels, preserve `H_P`, `H_GEOM`, `H_G`, `H_ρ`, `H_T`, `S_REF`, `c_REF`, `C_L,MAX`, `N_Z`, `V_S`, and the lowercase subscript in `q_c`.

## Tooling

- Put temporary scripts, dumps, and test artifacts in ignored `scratch/`. Remove them after use. Delete one-off scripts after running them and remove generators that can no longer reproduce committed output.
- Make Python scripts under `tools/` runnable without command-line arguments. Define defaults near the top, allow flags to override defaults, and guard indexed `sys.argv` reads.
- Use GitHub for source and documentation and Google Drive for backups of user settings and data. Keep credentials, tokens, certificates, keystores, and service-account keys outside the checkout. Supply credential paths through environment variables. Keep build outputs, including APKs and AABs, out of Git.

## Releases

- Follow the [release checklist](docs/release_checklist.md). Verify redistribution permission before including vendored B4A archives in a public source package.
- For Android, increment `#VersionCode` and update `#VersionName` in `AeroCalculator.b4a`. Use `B4ABuilder.exe` and the locally configured upload keystore with alias `upload` to build `Objects/AeroCalculator.aab` and `Objects/AeroCalculator.apk`.
- Write `docs/release_notes_<version>.txt` in locale blocks such as `<en-US>` and `<pt-BR>`. Keep each block within 500 characters and remove internal markup from the public text.
- Publish to Google Play automatically when a release is ready; no maintainer approval is needed. Use Play Console or `python tools/upload_playstore.py`. For the script, enable the Google Play Android Developer API, set `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON` to the local service-account key, and pass the intended `--track` explicitly. The script defaults to production.
- For web releases, sync the version in `web/package.json`, run the web checks, and confirm [GitHub Pages](https://gitzambrano.github.io/AeroCalculator/) serves the current `main` build.
