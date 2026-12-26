# Releasing

Both packages (`flintlang` and `nx-flint`) are published together by `.github/workflows/release.yml`
when a GitHub release is published. It uses PyPI Trusted Publishing, so no API token is stored anywhere.

## One-time setup (Aseem, on pypi.org and github.com)

Neither project exists on PyPI yet, so each needs a *pending* publisher:

1. Log in at https://pypi.org, open **Your account → Publishing** (https://pypi.org/manage/account/publishing/).
2. Under **Add a new pending publisher**, choose **GitHub** and fill in:
   - PyPI Project Name: `flintlang`
   - Owner: `okarin1511`
   - Repository name: `flintlang`
   - Workflow name: `release.yml`
   - Environment name: `pypi`

   and click **Add**.
3. Do the same again with PyPI Project Name `nx-flint` and Environment name **`pypi-nx-flint`** (all
   other fields identical). PyPI refuses two pending publishers with the same repository, workflow and
   environment, which is why each project has its own environment.
4. On GitHub, **Settings → Environments** has `pypi` and `pypi-nx-flint`, each limited to `v*` tags and
   with the maintainer as required reviewer, so every upload waits for a click.

The first successful upload turns each pending publisher into a normal one and creates the project.

## Each release

1. Set the same `version` in `packages/flint/pyproject.toml` and `packages/nx-flint/pyproject.toml`
   (the workflow refuses a tag that differs from either), commit and push.
2. Create a GitHub release with tag `vX.Y.Z` (e.g. `v0.1.0`) and publish it.
3. The workflow builds sdists and wheels for both, installs the wheels in a fresh virtualenv and checks
   `flint run`, `flint build` and the NetworkX backend, then (after your approval, if you set a reviewer)
   uploads to PyPI.

Users then install with `pip install flintlang nx-flint` (clang++ is needed at run time, as before).
