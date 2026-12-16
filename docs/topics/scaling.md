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

## State reads

The costs below count calls from Salt to Dashboard before a change.
Login, write checks, polling and post-write verification are additional.

| Resource | Lookup | Limits |
| --- | --- | --- |
| Host | Search orchestrator hosts by name in sorted pages of 50 | Substrings can match multiple pages. Only exact names qualify. |
| OSD device class | Search numeric ID ascending with limit 1 | Dashboard still examines the OSD map. The state rejects a different ID. |
| Individual OSD flags | Read the raw flag map once for a group | Pass all selected IDs to one state. Removal checks still read the map. |
| Existing RGW user | One direct read without statistics | Tenant identities are compared before use. |
| Existing bucket | One direct read | The manager may fetch multiple bucket settings internally. |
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

## Upstream contracts

- [Host controller](https://github.com/ceph/ceph/blob/umbrella/src/pybind/mgr/dashboard/controllers/host.py)
- [OSD controller](https://github.com/ceph/ceph/blob/umbrella/src/pybind/mgr/dashboard/controllers/osd.py)
- [Dashboard pagination](https://github.com/ceph/ceph/blob/umbrella/src/pybind/mgr/dashboard/services/_paginate.py)
- [RGW controllers](https://github.com/ceph/ceph/blob/umbrella/src/pybind/mgr/dashboard/controllers/rgw.py)
