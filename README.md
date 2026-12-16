# Salt Extension for Ceph 21 (Umbrella)

`saltext.ceph` connects Salt to the public Ceph Dashboard REST API.
Use a minion, masterless Salt or salt-ssh to inspect resources and apply
SLS states. Cephadm handles daemon placement. No Ceph CLI is required.

## Upgrade to 1.0.0

Replace the former plan, apply and running runner calls with Salt's
`state.apply test=True`, `state.apply` and `saltutil.running` on your control
minion. Configure the cluster FSID on the profile. Schedule only one state
run per cluster at a time. Restart long-running Salt processes after upgrading.

## What is included

- Typed execution modules and matching salt-ssh wrappers for the public Dashboard
  controllers: cluster and cephadm, hosts, services, OSDs, pools, CRUSH, CephFS,
  RBD, NFS, iSCSI, SMB, RGW, NVMe-oF, CephX and Dashboard administration,
  observability, tasks, feature availability, the current Dashboard MOTD,
  integrations, and multi-cluster management.
- Declarative states for resources whose current value can be read and compared
  reliably. States support Salt test mode, asynchronous Dashboard tasks, a
  post-write read, and explicit confirmation for destructive changes.
- An optional master runner for connectivity and task inspection.
- Read-only health, task, and certificate beacons with bounded, redacted events.
- A shared synchronous HTTP client with TLS verification, strict profiles,
  request validation, safe errors, token refresh, and wrong-cluster protection.

The [support matrix][support] records the exact boundary between
declarative resources, imperative operations, Reef-compatible endpoints, and
current-only endpoints. The [controller inventory][controllers]
maps the upstream source tree and explains every reviewed exclusion. Private
`/ui-api` routes and CLI-only manager methods are deliberately excluded.

## Deployment model

Install the extension only where Salt calls the Dashboard API: one dedicated
control minion per cluster, a masterless `salt-call --local` node, or a salt-ssh
controller. Ceph cluster hosts do not need Salt for API-based management.

Configure a profile outside the state repository, for example in an encrypted
pillar or protected Salt configuration:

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

Keep credentials out of Git, command arguments, job caches, and event payloads.
Mutating calls verify `expected_fsid` before the first write. See the
[API client guide][api-client] for the complete profile contract and the
[permissions guide][permissions] for a least-privilege Dashboard role.

A resource can then be managed in ordinary SLS:

```yaml
archive-pool:
  ceph_pool.present:
    - name: archive
    - pool_type: replicated
    - pg_num: 32
    - application_metadata:
        - rbd
```

Save the example as `/srv/salt/ceph/cluster.sls`. Check the active manager
version, preview changes and apply on the same minion.

```console
salt -L ceph-control ceph_summary.compatibility
salt -L ceph-control state.apply ceph.cluster test=True
salt -L ceph-control state.apply ceph.cluster
```

Removing a declaration leaves the resource intact. Use the corresponding
absent state and its required confirmation for intentional deletion.

## Large clusters

Use bounded pages for inventory. An unqualified list can still request the
entire collection. Keep facts, service instances and RGW statistics off
unless required.

```console
salt-call --local ceph_host.list offset=0 limit=50 include_service_instances=false
salt-call --local ceph_osd.list offset=0 limit=50
salt-call --local ceph_service.list offset=0 limit=50
salt-call --local ceph_rgw_bucket.list_buckets uid=alice stats=false
salt-call --local ceph_rgw_user.get_user alice stats=false
```

See the [scaling guide][scaling] for state lookup costs and Dashboard limits.

## Install and develop

Install the package in the Python environment that runs Salt:

```console
salt-pip install saltext.ceph==1.0.0
```

For development, install a checkout with its test dependencies:

```console
git clone https://github.com/glebrodionov94/saltext-ceph.git
cd saltext-ceph
uv venv --python 3.11
uv pip install -e ".[tests,dev,docs,build]" "salt==3006.27"
python -m pytest tests/unit -q
```

The distribution is named `saltext.ceph` and registers a `salt.loader` entry
point. Python 3.10+ and Salt 3006+ are supported package targets. CI exercises
Salt 3006 and 3008; live Dashboard smoke tests are opt-in because they require a
real cluster.

See [installation][installation], [development][development], [live cluster
testing][live-testing], and [release][releasing] for the complete workflows.
Security reports belong in a private [GitHub Security Advisory][security], not a
public issue.

## Project layout

```text
src/saltext/ceph/
  modules/          Salt execution modules
  states/           Declarative state modules
  utils/ceph/       HTTP client and typed controller adapters
  wrapper/          Controller-side salt-ssh functions
  runners/          Master-side connectivity and task runner
  beacons/          Read-only transition detectors
tests/               Unit and opt-in live integration tests
docs/                Sphinx guides and generated API reference
changelog/           Towncrier news fragments
tools/               Development and distribution checks
```

The scaffold was generated with
[salt-extension-copier](https://salt-extensions.github.io/salt-extension-copier/),
using [saltext-vault](https://github.com/salt-extensions/saltext-vault) as a
structural reference. The project is licensed under Apache-2.0; see
[LICENSE][license] and [NOTICE][notice].

[api-client]: https://github.com/glebrodionov94/saltext-ceph/blob/main/docs/topics/api-client.md
[controllers]: https://github.com/glebrodionov94/saltext-ceph/blob/main/docs/topics/controller-coverage.md
[development]: https://github.com/glebrodionov94/saltext-ceph/blob/main/docs/topics/development.md
[installation]: https://github.com/glebrodionov94/saltext-ceph/blob/main/docs/topics/installation.md
[license]: https://github.com/glebrodionov94/saltext-ceph/blob/main/LICENSE
[live-testing]: https://github.com/glebrodionov94/saltext-ceph/blob/main/docs/topics/live-testing.md
[notice]: https://github.com/glebrodionov94/saltext-ceph/blob/main/NOTICE
[permissions]: https://github.com/glebrodionov94/saltext-ceph/blob/main/docs/topics/permissions.md
[releasing]: https://github.com/glebrodionov94/saltext-ceph/blob/main/docs/topics/releasing.md
[scaling]: https://github.com/glebrodionov94/saltext-ceph/blob/main/docs/topics/scaling.md
[security]: https://github.com/glebrodionov94/saltext-ceph/security/policy
[support]: https://github.com/glebrodionov94/saltext-ceph/blob/main/docs/topics/support.md
