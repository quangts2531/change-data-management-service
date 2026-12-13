# Rehearsal
The offline demo ran from the lab root and wrote demo.json. Two source keys generated exactly three history rows, the second workbook produced two duplicates, and the late webhook was stale. tests/test_recovery.py covered lost acknowledgement, restarting both engine processes and writer exit before commit. A clean Git checkout rerun is recorded in clean.txt. The proposed ten-minute presentation order is in docs/demo.md.

The clean checkout at eb36ee3 used a new venv populated from the offline package copies, fresh temporary data directories, and the README commands (pip check, Compose config, pytest and offline demo). No previous DB was reused. See clean.txt for the exact checkout, test result and replay history. Install-from-PyPI and a clean Docker build remain outstanding.
