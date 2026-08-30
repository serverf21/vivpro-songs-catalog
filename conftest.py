# Lets tests import `backend.normalize` / `backend.api` regardless of where
# pytest is invoked from. Having this file at the repo root puts the root on
# sys.path via pytest's rootdir-insertion when it collects this conftest.
