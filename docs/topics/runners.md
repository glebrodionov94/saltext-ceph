# Master runner

`saltext.ceph` provides one master-side runner. It is optional: all
execution and state modules also work with `salt-call --local` on a single
management node.

## Direct API runner

The `ceph` runner resolves `ceph:profiles` from the Salt master configuration.
It exposes a small operational surface for connectivity and asynchronous task
inspection:

```console
salt-run ceph.ping profile=default
salt-run ceph.tasks name=service/create
salt-run ceph.wait_task service/create metadata='{"service_name":"rgw.site"}'
salt-run ceph.clear_cache
```

Task output recursively masks credential fields and omits `exception` and
`ret_value`. An attended diagnostic can request the original Dashboard payload
with `include_secrets=true`; do not use that option in CI because Salt job caches
may retain the response. A `wait_task` metadata filter is also recorded as a
runner argument, so use only non-secret identifiers in that filter.
