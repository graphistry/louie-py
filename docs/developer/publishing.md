# Publishing Guide

How to publish new releases of the Louie.ai Python client to PyPI.

## Quick Release Process

1. **Prepare**: Ensure all changes are merged to `main` and CI passes locally (`./scripts/ci-local.sh`)
2. **Update CHANGELOG.md (via PR)**: Open and merge a release PR moving items from `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD`
3. **Tag & Release**: Create and publish a GitHub release with tag `vX.Y.Z` targeting `main`
4. **Automated**: `.github/workflows/publish.yml` builds, screens archives, publishes to TestPyPI, then publishes to PyPI automatically

## Detailed Steps

### 1. Create GitHub Release

1. Go to [Releases page](https://github.com/graphistry/louie-py/releases)
2. Click "Draft a new release"
3. Create tag `vX.Y.Z` targeting `main`
4. Copy the `CHANGELOG.md` section as release description (or run `gh release create vX.Y.Z --target main --title "vX.Y.Z" --notes-file <notes.md>`)
5. Click "Publish release"

### 2. Automated Publishing

The `.github/workflows/publish.yml` workflow (triggered on `release: [published]` for tags starting with `v`, or manual `workflow_dispatch`; releases with other tags, such as PR screenshot asset releases, publish nothing):
- Builds sdist and wheel using `setuptools_scm` versioning (from the `vX.Y.Z` git tag)
- Screens both archives with `python scripts/ci/check_sdist.py dist/*.tar.gz dist/*.whl` (`detect-secrets` + artifact hygiene)
- Publishes to TestPyPI first, then publishes to PyPI using OIDC trusted publishing (no manual PyPI tokens)

### 3. Verify Release

```bash
pip install louieai==X.Y.Z
python -c "import louieai; print(louieai.__version__)"
```

## Version Management

Uses `setuptools_scm` for automatic versioning:
- Version derived from git tags (no manual version files)
- Development: `0.1.0.dev5+g1234567` 
- Releases: `0.1.0`

Check version: `python -c "from setuptools_scm import get_version; print(get_version())"`

## Emergency Manual Publishing

```bash
git checkout vX.Y.Z
rm -rf dist/ build/ *.egg-info
python -m build
python scripts/ci/check_sdist.py dist/*.tar.gz dist/*.whl
python -m twine upload dist/*  # Requires PyPI token
```

## Troubleshooting

**Build failures**: Check tests pass locally, verify `pyproject.toml` and tag format (`vX.Y.Z`)

**Publishing failures**: Check GitHub Actions logs, verify trusted publishing configured

**Version conflicts**: Ensure tag doesn't exist, check PyPI, use higher version
