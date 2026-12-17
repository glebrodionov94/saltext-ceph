# Large clusters

## Inspecting inventory

The host, OSD and service execution modules preserve the original list
contract. Set `limit` explicitly. The default `-1` requests all entries.
Start at offset zero, keep the same sort and filters and advance by the
number of entries returned. A short page typically ends a scan. If the
reported total disagrees with returned rows, recheck the inventory before
taking action. Umbrella's OSD controller sets its count before filtering,
so a filtered result can have a much smaller count than the header suggests.
Pages are separate reads and do not form a consistent snapshot.

```console
salt-call --local ceph_host.list sources='["orchestrator"]' limit=50 include_service_instances=false
salt-call --local ceph_osd.list search='"12"' limit=50 offset=0
salt-call --local ceph_service.list limit=50 offset=0
salt-call --local ceph_rgw_bucket.list_buckets uid=alice stats=false
salt-call --local ceph_rgw_user.get_user alice stats=false
```

## Choosing an inventory operation

| Need | Operation | Manager work in Umbrella |
| --- | --- | --- |
| Image count in one pool | `ceph_rbd.count` | All references in the pool, no image opens |
| Discover images | `ceph_rbd.page` | Enumerates references and opens selected images, including usage |
| Known images | `ceph_rbd.get_many` | One GET per spec with usage disabled, no pool-wide enumeration |
| Known RGW users | `ceph_rgw_user.get_many` | One GET per ID, with secret redaction and no detailed listing |
| Known CephX users | `ceph_users.get_many` | One full auth list per batch, filtered in the client |
| Buckets belonging to a user | `ceph_rgw_bucket.list_buckets uid=alice stats=false` | Server-side owner selection, no account-name enrichment |

See [RBD pagination](rbd.md) for the reference offsets and exact-read
contract. The generic short-page rule above is unsafe for RBD. Prefer exact
reads when the state already knows the identity. Serial requests reuse the
profile client without sharing it between threads.

## State reads

The costs below count calls from Salt to Dashboard before a change.
Login, write checks, polling and post-write verification are additional.

| Resource | Lookup | Limits |
| --- | --- | --- |
| Host | Search orchestrator hosts by name in sorted pages of 50 | Substrings can match multiple pages. Only exact names qualify. |
| OSD device class | Search numeric ID ascending with limit 1 | Dashboard still examines the OSD map. The state rejects a different ID. |
| Individual OSD flags | Read the raw flag map once for a group | Pass all selected IDs to one state. Removal checks still read the map. |
| Service | One name-filtered list, at most two rows | Reject duplicate or contradictory results. Certificate enrichment still runs. |
| Dashboard user or role | Direct GET by name | Only HTTP 404 represents absence. |
| Cluster setting | Direct GET by option name | Monitor config dump may still be read. |
| Pool | Names-only existence check then GET if present | Dashboard still visits all pools. |
| RBD image or snapshot | Direct image GET | Pin major 21 to disable usage by default. |
| Existing RGW user | One direct read requesting `stats=false` | Tenant identities are compared before use. |
| Existing bucket | One direct read | The manager also retrieves lifecycle progress and resolves owners internally. |
| Missing user or bucket | Detail lookup followed by ID listing on HTTP 404 | A listing failure or conflicting result stops the state. |

RGW's public Dashboard user and bucket controllers have no client-side
marker parameter. The ID list can still be large. Avoid repeated full scans,
especially when provisioning many missing resources. Filter buckets by owner
where possible. Detailed user enumeration can trigger one internal call per
user. The extension verifies the detailed result against a second ID listing
and rejects incomplete or changing inventories.

For a large rollout, separate resources into groups and run them on a single
control minion per cluster. Measure manager latency and memory before increasing
group sizes. Keep changes to one resource serial. With both profile guards
enabled, each resource write also reads the manager version and cluster FSID.
No stale inventory is cached across state calls.

## Implementation checks and upstream reports

Checked against [Ceph Umbrella 21.2.1](https://github.com/ceph/ceph/tree/98030858aceae0de604e678f99d373a2456e4218/src/pybind/mgr/dashboard).
Links below describe the source inspected and relevant upstream proposals.
An open proposal does not imply the fix is in the installed manager.

- [Image listing](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/pybind/mgr/dashboard/services/rbd.py#L425-L559)
  caches references for 30 seconds. In the worst case every page sorts the
  full pool again. [PR 51294](https://github.com/ceph/ceph/pull/51294)
  added the detail flag. [PR 60007](https://github.com/ceph/ceph/pull/60007)
  proposed the equivalent on lists and was closed without merging.
  The [ceph-users archive](https://lists.ceph.io/hyperkitty/list/ceph-users%40ceph.io/2023/12/)
  includes reports of slow image listings on earlier releases.
- [User enumeration](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/pybind/mgr/dashboard/controllers/rgw.py#L954-L991)
  returns from inside the loop in detailed mode. The [Admin Ops default](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/rgw/driver/rados/rgw_rest_user.cc#L60-L70)
  is 1,000 users per page.
- [RGW client](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/pybind/mgr/dashboard/services/rgw_client.py)
  and [bucket controller](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/pybind/mgr/dashboard/controllers/rgw.py#L634-L781)
  determine S3 payload types and update side effects. [PR 75315](https://github.com/ceph/ceph/pull/75315)
  discusses account-list timeouts with `stats=true`. [PR 74617](https://github.com/ceph/ceph/pull/74617)
  documents the UID forwarding problem. The adapter rejects ambiguous UID filters.
- [Service pagination](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/pybind/mgr/dashboard/services/orchestrator.py#L98-L117)
  searches several fields and may repeat the same service. [PR 74937](https://github.com/ceph/ceph/pull/74937)
  concerns UI filtering after pagination. Salt keeps the API results, including
  core services that the UI may hide.

## Other upstream controllers

- [Host controller](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/pybind/mgr/dashboard/controllers/host.py)
- [OSD controller](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/pybind/mgr/dashboard/controllers/osd.py)
- [Dashboard pagination](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/pybind/mgr/dashboard/services/_paginate.py)
- [RGW controllers](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/pybind/mgr/dashboard/controllers/rgw.py)
