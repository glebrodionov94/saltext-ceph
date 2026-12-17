# RGW buckets

`ceph_rgw_bucket` manages the public Dashboard bucket controller. The API is a
Dashboard facade over RGW Admin Ops and S3 operations; it is distinct from an
application's S3 data path.

| Function group | Dashboard request | API version | Releases |
| --- | --- | --- | --- |
| list | `GET /api/rgw/bucket` | `1.1` | Reef and current |
| get/create/update/delete | `/api/rgw/bucket[/{bucket}]` | `1.0` | Reef and current |
| encryption | `/api/rgw/bucket/{set,get,delete}Encryption*` | `1.0` | Reef and current |
| lifecycle | `/api/rgw/bucket/lifecycle` | `1.0` | current only |
| notifications | `/api/rgw/bucket/notification` | `1.0` | current only |
| rate limits | `/api/rgw/bucket[/{bucket_id}]/ratelimit` | `1.0` | current only |

Bucket names and tenant-qualified names are percent-encoded as one route
segment. The list controller has no public marker, offset, or limit parameters.
`stats=true` changes its response from names to bucket mappings.

```bash
salt-call --local ceph_rgw_bucket.list_buckets stats=true
salt-call --local ceph_rgw_bucket.get_bucket tenant/data
salt-call --local ceph_rgw_bucket.create_bucket data alice
salt-call --local ceph_rgw_bucket.update_bucket data bucket-id \
  mfa_token_pin_source=/run/secrets/rgw-mfa-pin
salt-call --local ceph_rgw_bucket.delete_bucket data confirm=true
```

`update_bucket` performs a read before a write when encryption or lifecycle is
omitted. This compensates for the current Ceph controller's defaults: an
omitted `encryption_state` is interpreted as disabled, and an omitted
`lifecycle` enters the lifecycle deletion branch. The adapter reads the bucket
and sends its existing values. It also derives an omitted `uid` from that read,
avoiding a current-controller null-owner failure. Reef's response naturally
omits the current-only lifecycle field. An explicit lifecycle value of `{}` is
a delete operation and requires `confirm_lifecycle_delete=true`. Explicitly
setting `encryption_state=false` removes encryption configuration from the
bucket and requires `confirm_encryption_disable=true`; disabling an existing
replication policy requires `confirm_replication_disable=true`.

Reef requires `uid` on update; current Ceph makes it optional. Current Ceph
adds `replication` to create/update and `lifecycle` to update. Those fields are
omitted unless supplied, preserving the Reef contract.

## Policy and lifecycle payloads

A bucket policy can be a Salt mapping or JSON object text. The adapter sends
compact JSON **inside a string field**. The GET response usually contains a
JSON object or `null` for `NoSuchBucketPolicy`. The state also accepts a JSON
object encoded as text. It refuses to overwrite a malformed or missing field.

```yaml
logs-require-tls:
  ceph_rgw_bucket.policy_present:
    - name: logs
    - policy:
        Version: '2012-10-17'
        Statement:
          - Sid: RequireTLS
            Effect: Deny
            Principal: '*'
            Action: 's3:*'
            Resource:
              - arn:aws:s3:::logs
              - arn:aws:s3:::logs/*
            Condition:
              Bool:
                'aws:SecureTransport': 'false'
```

This state replaces the entire policy. Preview the full document with
`test=True`. A generic bucket PUT also links the owner and can reapply
retention, encryption and lifecycle. On a profile pinned to 21, the adapter
checks the physical bucket ID and requires the current lock status. It
preserves the existing mode and positive retention period of a locked bucket
when omitted. Ambiguous retention stops the update. These operations are
separate calls inside Dashboard. Avoid concurrent editors and inspect the
bucket if an operation fails.

For `tags`, use a key/value mapping, a list of `Key` and `Value` objects, or
S3 Tagging XML. Dashboard parses XML and can silently ignore JSON tags.
Lifecycle mappings are encoded as XML with explicit repetition of `Rule`.
This preserves a lifecycle `Filter` containing a prefix or tag, which the
Dashboard JSON converter can otherwise treat as a notification filter.
Use the dedicated lifecycle state for lifecycle-only changes. Set a stable
`ID` when you need to address an individual rule. For anonymous rules the
state ignores RGW-generated IDs during comparison while checking the rule
content and number of occurrences. Empty rule lists are invalid. Use
`lifecycle_absent` with confirmation to remove a policy.

## Encryption

The encryption configuration changed incompatibly. Current Ceph accepts a
structured `config` mapping for `vault` or `kmip`. Reef accepts flattened
fields. `set_encryption_config reef_legacy=true` selects the Reef payload;
without it the adapter validates the current `VaultConfig` or `KmipConfig`
shape. `config_source` must point to an absolute, regular, non-symlink JSON
file, which keeps Vault/KMIP credentials out of Salt job arguments. MFA PINs
use the same boundary through `mfa_token_pin_source`. Returned tokens,
passwords, certificate keys, and key paths are redacted.
`get_encryption_config include_secrets=true` is the explicit escape hatch.

Both controller overloads that use `{}` as deletion (`set_lifecycle` and
`set_notifications`) require `confirm_delete=true`. All explicit DELETE calls
also require `confirm=true`. Bucket deletion remains subject to Ceph's own
empty-bucket check.

Dashboard does not decorate these RGW methods as asynchronous tasks. The
extension still preserves the HTTP status and body, including a `202` returned
by a particular Ceph build, without claiming that acceptance means convergence.

Sources: [current controller](https://github.com/ceph/ceph/blob/main/src/pybind/mgr/dashboard/controllers/rgw.py),
[Reef controller](https://github.com/ceph/ceph/blob/reef/src/pybind/mgr/dashboard/controllers/rgw.py),
[RGW administration](https://docs.ceph.com/en/latest/radosgw/admin/), and
[bucket notifications](https://docs.ceph.com/en/latest/radosgw/notifications/).

## Bucket notifications on Ceph 21

The Dashboard GET returns a list of topics. One event can be a string and
multiple events are a list. A default subscription includes object creation
and removal. This declaration accepts the native fields and SDK aliases.

```yaml
logs-events:
  ceph_rgw_bucket.notifications_present:
    - name: finance/logs
    - owner: 'finance$svc'
    - notification:
        TopicConfigurations:
          - Id: archived
            TopicArn: arn:aws:sns:zonegroup:finance:archive
            Events:
              - s3:ObjectCreated:Put
              - s3:ObjectCreated:CompleteMultipartUpload
            Filter:
              S3Key:
                FilterRules:
                  - Name: suffix
                    Value: .gz
```

The execution module generates S3 XML with repeated `TopicConfiguration`,
`Event` and `FilterRule` elements. The state compares the complete set of
topics. A nonempty RGW PUT merges entries. A request that would omit an
existing ID or change its destination fails before the PUT. Remove obsolete
IDs explicitly with `ceph_rgw_bucket.delete_notification` and `confirm=true`.

RGW interprets a document without topic entries as a request to remove all
notifications. Empty input to `notifications_present` is refused.
`notifications_absent` checks every ID before the first deletion and requires
`confirm=true`. The execution module accepts a complete S3 XML document,
a mapping or a GET-style list. Clearing via an empty configuration requires
`confirm_delete=true` and sends an empty S3 XML document.

Use `tenant/bucket` for tenant resources. Lifecycle endpoints receive the
tenant separately. Notification and encryption endpoints receive an S3
name such as `tenant:bucket`. Conflicting tenant arguments stop the request.

## Bucket encryption on Ceph 21

Use `s3` for AES256 or `kms` with a nonblank `key_id` for aws:kms. The adapter translates
the alias on bucket create and update. The KMS provider configuration endpoint
still uses the original alias. The encryption state reads the encryption rule
directly. A matching rule needs no full bucket read. Dashboard only enables
encryption on a previously disabled bucket. Changing an active algorithm or
key requires S3 PutBucketEncryption. The state never toggles encryption to
work around this restriction.

## Verified source paths

- [Dashboard routing and owner resolution](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/pybind/mgr/dashboard/controllers/rgw.py#L709-L878)
- [Dashboard notification reads and writes](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/pybind/mgr/dashboard/services/rgw_client.py#L1363-L1428)
- [S3 topics and default events](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/rgw/rgw_pubsub.cc#L91-L129)
- [RGW merge and clear logic](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/rgw/rgw_rest_pubsub.cc#L1335-L1448)
- [Bucket encryption rule](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/rgw/rgw_bucket_encryption.cc)
- [Lifecycle rule serialization](https://github.com/ceph/ceph/blob/98030858aceae0de604e678f99d373a2456e4218/src/rgw/rgw_lc_s3.cc#L307-L345)
