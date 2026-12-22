# Deployment secret scan

The deployment audit scanned all 186 Git blobs reachable from local refs and the tracked and untracked working files for common provider keys, GitHub tokens, private keys and credentialed PostgreSQL URLs. No matches were found in Git history.

The private, ignored `.env` contained a provider key and database credentials, as expected. No values were displayed. Keep this file ignored and enter its values in the hosting dashboards. Pattern scanning cannot detect every possible secret. Rotate credentials if they have been shared elsewhere.
