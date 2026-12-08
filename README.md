# AeroCalculator

AeroCalculator is a flight-dynamics calculator for Android and the web. It calculates standard atmosphere, altitude, airspeed (TAS, CAS, EAS, and Mach), aerodynamic quantities, maneuvers, and wind. Aircraft profiles store geometry, masses, and maximum lift coefficients by flap setting.

[Open the web app](https://gitzambrano.github.io/AeroCalculator/) · [Get the Android app on Google Play](https://play.google.com/store/apps/details?id=flightdyn.aerocalculator)

- **Android.** Use optional GPS, pressure, and temperature inputs. GPS geometric altitude requires a valid mean sea level (MSL) fix from Android API 34 or later or a matching receiver NMEA GGA fix. If neither fix is available, enter geometric altitude manually.
- **Web.** Install the browser app for offline use after the first load. Import and export Android-compatible aircraft profiles through `airplanes.txt`.

## Build and test

- **Android.** Open `AeroCalculator.b4a` in B4A 13.7 or later for Android API 36. Install the [required libraries](docs/dependencies.md). For command-line builds, set `B4A_BUILDER` to the path to `B4ABuilder.exe` and run [the PowerShell wrapper](tools/b4a_build.ps1). For a signed build, pass `-KeyFile` and `-KeyAlias`. Without `-KeyPassword`, the wrapper reads the DPAPI-encrypted `upload-password.dpapi` beside the key.
- **Web.** See the [TypeScript and Vite setup instructions](web/README.md).
- **Repository checks.** Run these commands from the repository root with Python 3.10 or later. The portable suite uses only the standard library and also runs in GitHub Actions.

  ```text
  python tests/run_all_tests.py
  python tools/check_repo.py --strict-warnings
  python tools/source_inventory.py
  ```

## Documentation

- [User guide](docs/user_guide.md), [calculations](docs/calculations.md), and [units and conventions](docs/units_and_conventions.md)
- [Software requirements](docs/software_requirements.md), [architecture and source layout](docs/architecture.md), and [current behavior](docs/current_behavior.md)
- [Verification strategy](docs/verification.md), [release checklist](docs/release_checklist.md), and [agent instructions](AGENTS.md)

Use [GitHub](https://github.com/gitzambrano/AeroCalculator) for source and project documentation. Use Google Drive for backups of exported user settings and data. Keep signing keys and credentials in secure storage outside the checkout.

[RotorCalculator](https://github.com/gitzambrano/RotorCalculator) is the sibling project that owns its rotor calculation engine and documents related engineering conventions.

Developed by Gustavo José Zambrano. See the [license](LICENSE.txt) and [third-party notices](THIRD_PARTY_NOTICES.md).
