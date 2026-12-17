# Salt Extension for Ceph

`saltext.ceph` lets you inspect and manage a Ceph 21 (Umbrella) cluster from
Salt through the Ceph Dashboard REST API. Use execution modules to query
resources and Salt states to preview and apply changes. A single control
minion can manage the cluster without installing the Ceph CLI.

## Security

Report vulnerabilities in this extension privately through the
[project security policy][security]. Remove credentials and cluster
identifiers from reports. For vulnerabilities in Salt itself, follow
[Salt's security guide][salt-security].

## User Documentation

The [user documentation][docs] covers execution modules, states, salt-ssh
wrappers, runners and beacons. The [support matrix][support] lists the
operations available for each resource.

[saltext.ceph][pypi] requires Python 3.10+ and Salt 3006+. With
[Salt onedir][installation], install it on the control minion.

```bash
salt-pip install saltext.ceph
```

Set the [Dashboard profile][profiles] in `/etc/salt/minion.d/ceph.conf`.
Replace the example URL, account, file paths and FSID with your own values.
Use the Dashboard root URL without `/api` and grant only the
[permissions][permissions] you need.

```yaml
ceph:
  profiles:
    default:
      url: https://ceph.example:8443
      username: salt-automation
      password_file: /run/secrets/ceph-dashboard-password
      verify: /etc/salt/pki/ceph-dashboard-ca.pem
      expected_major: 21
      expected_fsid: 11111111-1111-1111-1111-111111111111
```

Restart the minion. On the same host, check the active manager version
and preview a replicated pool. With `test=True`, Salt reports the changes
it would make without modifying the pool.

```bash
salt-call --local ceph_summary.compatibility
salt-call --local state.single ceph_pool.present name=archive pg_num=32 pool_type=replicated test=True
```

For large clusters, prefer `ceph_rbd.get_many` when you know the image
names. The [scaling guide][scaling] explains when to use exact reads,
pagination and statistics for RBD, RGW, hosts, OSDs and services.

## Contributing

See the [contribution guidelines][contributing] for project conventions.
The [Salt Extensions guide][salt-extensions-guide] covers
[writing tests][writing-tests],
[running tests][running-tests], [writing documentation][writing-docs] and
[building the documentation][rendering-docs].

### Quickstart

Clone the upstream repository and choose one setup method below.

```bash
git clone --origin upstream https://github.com/glebrodionov94/saltext-ceph.git
cd saltext-ceph
```

#### Automatic

Start with a fresh checkout. The setup script uses Python 3.14 and can
replace an existing virtual environment if its Python version differs.
It installs the extension, development dependencies and pre-commit hooks.

```bash
make dev
source .venv/bin/activate
```

Without Make, run `python3 tools/initialize.py` in place of `make dev`.
If you use [direnv][direnv], review `.envrc.example`, copy it to `.envrc`
and run `direnv allow` to set up and activate the environment automatically.

#### Manual

For a Python 3.11 environment with Salt 3006, use [uv][uv] or follow the
[manual setup guide][first-steps].

```bash
uv venv --python 3.11
source .venv/bin/activate
uv pip install -e ".[tests,dev,docs,build]" "salt==3006.27"
python -m pre_commit install
```

See the [development guide][development] for PowerShell activation and
additional checks.

### Pull request

Create a feature branch with `git switch -c my-feature`. After making your
changes, run the checks below. Unit tests need no Ceph cluster.
[Live tests][live-tests] are opt-in.

```bash
python -m pytest tests/unit -q
python -m pre_commit run --all-files
```

Include a [news fragment][changelog] in `changelog/` for user-facing
changes such as new features and bug fixes. Documentation-only changes
do not need a fragment.

Commit your changes, add your fork as `origin` and push your branch.
Replace `YOUR-USERNAME` with your GitHub username.

```bash
git remote add origin https://github.com/YOUR-USERNAME/saltext-ceph.git
git push -u origin my-feature
```

[Open a pull request][submitting-pr] against `main`. Include the Salt and
Ceph versions you tested and describe how to reproduce the result.

### Ways to contribute

- Share a working SLS example with credentials and cluster identifiers removed.
- Help reproduce [issues][issues] with sanitized Dashboard responses.
- Review [pull requests][prs] for idempotence, test mode and behavior on
  large clusters. [Conventional Comments][comments] can help clarify feedback.

[security]: https://github.com/glebrodionov94/saltext-ceph/security/policy
[salt-security]: https://github.com/saltstack/salt/blob/master/SECURITY.md
[docs]: https://glebrodionov94.github.io/saltext-ceph/
[support]: https://glebrodionov94.github.io/saltext-ceph/topics/support.html
[pypi]: https://pypi.org/project/saltext.ceph/
[installation]: https://glebrodionov94.github.io/saltext-ceph/topics/installation.html
[profiles]: https://glebrodionov94.github.io/saltext-ceph/topics/api-client.html#connection-profiles
[permissions]: https://glebrodionov94.github.io/saltext-ceph/topics/permissions.html
[scaling]: https://glebrodionov94.github.io/saltext-ceph/topics/scaling.html
[contributing]: https://github.com/glebrodionov94/saltext-ceph/blob/main/CONTRIBUTING.md
[salt-extensions-guide]: https://salt-extensions.github.io/salt-extension-copier/
[writing-tests]: https://salt-extensions.github.io/salt-extension-copier/topics/testing/writing.html
[running-tests]: https://salt-extensions.github.io/salt-extension-copier/topics/testing/running.html
[writing-docs]: https://salt-extensions.github.io/salt-extension-copier/topics/documenting/writing.html
[rendering-docs]: https://salt-extensions.github.io/salt-extension-copier/topics/documenting/building.html
[direnv]: https://direnv.net/
[uv]: https://docs.astral.sh/uv/
[first-steps]: https://salt-extensions.github.io/salt-extension-copier/topics/creation.html#initialize-the-python-virtual-environment
[development]: https://glebrodionov94.github.io/saltext-ceph/topics/development.html
[live-tests]: https://glebrodionov94.github.io/saltext-ceph/topics/live-testing.html
[changelog]: https://salt-extensions.github.io/salt-extension-copier/topics/documenting/changelog.html#procedure
[submitting-pr]: https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/creating-a-pull-request-from-a-fork
[issues]: https://github.com/glebrodionov94/saltext-ceph/issues
[prs]: https://github.com/glebrodionov94/saltext-ceph/pulls
[comments]: https://conventionalcomments.org/
