"""Declarative RGW bucket state tests."""

from unittest.mock import Mock

import pytest
from salt.exceptions import CommandExecutionError

from saltext.ceph.states import ceph_rgw_bucket as state
from saltext.ceph.utils.ceph.errors import APIError


def envelope(data=None, status=200):
    return {"status": status, "data": data, "headers": {}}


def bucket(**changes):
    value = {
        "bid": "data",
        "bucket": "data",
        "tenant": "",
        "id": "data.123",
        "owner": "alice",
        "versioning": "Suspended",
        "lock_enabled": False,
        "lock_mode": None,
        "lock_retention_period_days": None,
        "lock_retention_period_years": None,
        "bucket_policy": {},
        "replication": {
            "sync_policy_active": False,
            "replication_rules_configured": False,
            "policy": {},
        },
    }
    value.update(changes)
    return value


def bucket_reads(values=None, details=None):
    values = ["data"] if values is None else values
    details = bucket() if details is None else details
    return {
        "ceph_rgw_bucket.list_buckets": Mock(return_value=envelope(values)),
        "ceph_rgw_bucket.get_bucket": Mock(return_value=envelope(details)),
    }


@pytest.fixture(autouse=True)
def globals_(monkeypatch):
    monkeypatch.setattr(state, "__opts__", {"test": False}, raising=False)
    monkeypatch.setattr(state, "__salt__", {}, raising=False)


def test_present_is_idempotent_for_owner_and_lock(monkeypatch):
    salt = bucket_reads()
    salt["ceph_rgw_bucket.update_bucket"] = Mock()
    monkeypatch.setattr(state, "__salt__", salt)
    result = state.present("data", "alice", lock_enabled=False)
    assert result["result"] is True
    salt["ceph_rgw_bucket.list_buckets"].assert_not_called()
    salt["ceph_rgw_bucket.update_bucket"].assert_not_called()


def test_present_creates_with_creation_only_placement(monkeypatch):
    listing = Mock(return_value=envelope([]))
    create = Mock(return_value=envelope(status=201))
    salt = {
        "ceph_rgw_bucket.list_buckets": listing,
        "ceph_rgw_bucket.get_bucket": Mock(side_effect=[APIError(404), envelope(bucket())]),
        "ceph_rgw_bucket.create_bucket": create,
    }
    monkeypatch.setattr(state, "__salt__", salt)
    result = state.present("data", "alice", zonegroup="zg", placement_target="cold")
    assert result["result"] is True
    assert create.call_args.kwargs["zonegroup"] == "zg"
    assert "zonegroup" not in result["changes"]["new"]


def test_present_rejects_object_lock_enablement_drift(monkeypatch):
    monkeypatch.setattr(state, "__salt__", bucket_reads())
    result = state.present("data", "alice", lock_enabled=True, lock_mode="GOVERNANCE")
    assert result["result"] is False
    assert "immutable" in result["comment"]


def test_present_updates_owner_and_post_reads(monkeypatch):
    before = bucket(owner="bob")
    salt = bucket_reads(details=before)
    salt["ceph_rgw_bucket.get_bucket"].side_effect = [
        envelope(before),
        envelope(bucket()),
    ]
    salt["ceph_rgw_bucket.update_bucket"] = Mock(return_value=envelope(status=200))
    monkeypatch.setattr(state, "__salt__", salt)
    result = state.present("data", "alice", confirm_owner_change=True)
    assert result["result"] is True
    assert salt["ceph_rgw_bucket.update_bucket"].call_args.kwargs["uid"] == "alice"


def test_present_requires_confirmation_for_owner_change(monkeypatch):
    salt = bucket_reads(details=bucket(owner="bob"))
    salt["ceph_rgw_bucket.update_bucket"] = Mock()
    monkeypatch.setattr(state, "__salt__", salt)
    result = state.present("data", "alice")
    assert result["result"] is False
    assert "confirm_owner_change" in result["comment"]
    salt["ceph_rgw_bucket.update_bucket"].assert_not_called()


def test_absent_requires_confirmation(monkeypatch):
    salt = bucket_reads()
    salt["ceph_rgw_bucket.delete_bucket"] = Mock()
    monkeypatch.setattr(state, "__salt__", salt)
    result = state.absent("data")
    assert result["result"] is False
    salt["ceph_rgw_bucket.delete_bucket"].assert_not_called()


def test_versioning_suspend_requires_confirmation(monkeypatch):
    salt = bucket_reads(details=bucket(versioning="Enabled"))
    salt["ceph_rgw_bucket.update_bucket"] = Mock()
    monkeypatch.setattr(state, "__salt__", salt)
    result = state.versioning_present("data", "Suspended")
    assert result["result"] is False
    assert "confirm_suspend" in result["comment"]


def test_versioning_updates_and_post_reads(monkeypatch):
    before = bucket(versioning="Suspended")
    after = bucket(versioning="Enabled")
    salt = bucket_reads(details=before)
    salt["ceph_rgw_bucket.get_bucket"].side_effect = [envelope(before), envelope(after)]
    salt["ceph_rgw_bucket.update_bucket"] = Mock(return_value=envelope(status=200))
    monkeypatch.setattr(state, "__salt__", salt)
    result = state.versioning_present("data", "Enabled")
    assert result["result"] is True


def test_versioning_plans_enablement_from_current_off_status(monkeypatch):
    salt = bucket_reads(details=bucket(versioning="Off"))
    salt["ceph_rgw_bucket.update_bucket"] = Mock()
    monkeypatch.setattr(state, "__salt__", salt)
    monkeypatch.setattr(state, "__opts__", {"test": True})

    result = state.versioning_present("data", "Enabled")

    assert result["result"] is None
    assert result["changes"] == {"old": "Off", "new": "Enabled"}
    salt["ceph_rgw_bucket.update_bucket"].assert_not_called()


def test_versioning_enables_current_off_status_and_verifies(monkeypatch):
    before = bucket(versioning="Off")
    after = bucket(versioning="Enabled")
    salt = bucket_reads(details=before)
    salt["ceph_rgw_bucket.get_bucket"].side_effect = [envelope(before), envelope(after)]
    salt["ceph_rgw_bucket.update_bucket"] = Mock(return_value=envelope(status=200))
    monkeypatch.setattr(state, "__salt__", salt)

    result = state.versioning_present("data", "Enabled")

    assert result["result"] is True
    assert result["changes"] == {"old": "Off", "new": "Enabled"}
    assert salt["ceph_rgw_bucket.update_bucket"].call_args.kwargs["versioning_state"] == "Enabled"


def test_versioning_rejects_unknown_current_status(monkeypatch):
    salt = bucket_reads(details=bucket(versioning="Disabled"))
    salt["ceph_rgw_bucket.update_bucket"] = Mock()
    monkeypatch.setattr(state, "__salt__", salt)

    result = state.versioning_present("data", "Enabled")

    assert result["result"] is False
    assert "usable versioning status" in result["comment"]
    salt["ceph_rgw_bucket.update_bucket"].assert_not_called()


def test_encryption_reads_nested_s3_shape(monkeypatch):
    encryption = {
        "Status": "Enabled",
        "Rules": [
            {
                "ApplyServerSideEncryptionByDefault": {
                    "SSEAlgorithm": "aws:kms",
                    "KMSMasterKeyID": "key-1",
                }
            }
        ],
    }
    salt = bucket_reads()
    salt["ceph_rgw_bucket.get_encryption"] = Mock(return_value=envelope(encryption))
    salt["ceph_rgw_bucket.update_bucket"] = Mock()
    monkeypatch.setattr(state, "__salt__", salt)
    result = state.encryption_present("data", "kms", key_id="key-1")
    assert result["result"] is True
    salt["ceph_rgw_bucket.update_bucket"].assert_not_called()


def test_encryption_absent_requires_confirmation(monkeypatch):
    monkeypatch.setattr(
        state,
        "__salt__",
        {
            "ceph_rgw_bucket.get_encryption": Mock(
                return_value=envelope({"Status": "Enabled", "SSEAlgorithm": "AES256"})
            ),
            "ceph_rgw_bucket.delete_encryption": Mock(),
        },
    )
    result = state.encryption_absent("data")
    assert result["result"] is False
    assert "confirm=True" in result["comment"]


def test_lifecycle_compares_json_semantically(monkeypatch):
    get = Mock(return_value=envelope('{"Rules":[{"Status":"Enabled","ID":"expire"}]}'))
    set_ = Mock()
    monkeypatch.setattr(
        state,
        "__salt__",
        {"ceph_rgw_bucket.get_lifecycle": get, "ceph_rgw_bucket.set_lifecycle": set_},
    )
    result = state.lifecycle_present("data", {"Rules": [{"ID": "expire", "Status": "Enabled"}]})
    assert result["result"] is True
    set_.assert_not_called()


def test_lifecycle_normalizes_xml_derived_read_model(monkeypatch):
    current = {
        "LifecycleConfiguration": {
            "Rule": {
                "ID": "expire",
                "Prefix": "logs/",
                "Status": "Enabled",
                "Expiration": {"Days": "30"},
            }
        }
    }
    get = Mock(return_value=envelope(current))
    set_ = Mock()
    monkeypatch.setattr(
        state,
        "__salt__",
        {"ceph_rgw_bucket.get_lifecycle": get, "ceph_rgw_bucket.set_lifecycle": set_},
    )

    result = state.lifecycle_present(
        "data",
        {
            "Rules": [
                {
                    "ID": "expire",
                    "Prefix": "logs/",
                    "Status": "Enabled",
                    "Expiration": {"Days": 30},
                }
            ]
        },
    )

    assert result["result"] is True
    assert not result["changes"]
    set_.assert_not_called()


def test_lifecycle_absent_requires_confirmation(monkeypatch):
    monkeypatch.setattr(
        state,
        "__salt__",
        {
            "ceph_rgw_bucket.get_lifecycle": Mock(return_value=envelope({"Rules": [{}]})),
            "ceph_rgw_bucket.set_lifecycle": Mock(),
        },
    )
    result = state.lifecycle_absent("data")
    assert result["result"] is False
    assert "confirm=True" in result["comment"]


def test_notifications_update_uses_canonical_json_and_verifies(monkeypatch):
    before = []
    after = [{"Id": "events", "Topic": "arn:aws:sns::1:events", "Event": "s3:ObjectCreated:*"}]
    get = Mock(side_effect=[envelope(before), envelope(after)])
    set_ = Mock(return_value=envelope(status=200))
    monkeypatch.setattr(
        state,
        "__salt__",
        {"ceph_rgw_bucket.get_notifications": get, "ceph_rgw_bucket.set_notifications": set_},
    )
    result = state.notifications_present("data", {"TopicConfigurations": after})
    assert result["result"] is True
    assert set_.call_args.args[1] == [{**after[0], "Event": ["s3:ObjectCreated:*"]}]


def test_notifications_absent_deletes_each_readable_id(monkeypatch):
    before = {
        "TopicConfigurations": [{"Id": "events"}],
        "QueueConfigurations": [{"Id": "queue"}],
    }
    get = Mock(side_effect=[envelope(before), envelope({})])
    delete = Mock(return_value=envelope(status=204))
    monkeypatch.setattr(
        state,
        "__salt__",
        {
            "ceph_rgw_bucket.get_notifications": get,
            "ceph_rgw_bucket.delete_notification": delete,
        },
    )
    result = state.notifications_absent("data", confirm=True)
    assert result["result"] is True
    assert [call.args[1] for call in delete.call_args_list] == ["events", "queue"]


def test_notifications_absent_refuses_unknown_nonempty_shape(monkeypatch):
    monkeypatch.setattr(
        state,
        "__salt__",
        {
            "ceph_rgw_bucket.get_notifications": Mock(
                return_value=envelope({"UnknownConfigurations": [{"Id": "unsafe"}]})
            )
        },
    )
    result = state.notifications_absent("data", confirm=True)
    assert result["result"] is False
    assert "unsupported" in result["comment"]


def test_policy_updates_through_bucket_and_post_reads(monkeypatch):
    desired = {"Statement": [{"Effect": "Allow"}]}
    before = bucket(bucket_policy={})
    after = bucket(bucket_policy=desired)
    salt = bucket_reads(details=before)
    salt["ceph_rgw_bucket.get_bucket"].side_effect = [envelope(before), envelope(after)]
    salt["ceph_rgw_bucket.update_bucket"] = Mock(return_value=envelope(status=200))
    monkeypatch.setattr(state, "__salt__", salt)
    result = state.policy_present("data", desired)
    assert result["result"] is True
    assert (
        '"Effect":"Allow"'
        in salt["ceph_rgw_bucket.update_bucket"].call_args.kwargs["bucket_policy"]
    )


def test_replication_disable_requires_confirmation(monkeypatch):
    current = bucket(
        replication={
            "sync_policy_active": True,
            "replication_rules_configured": False,
        }
    )
    salt = bucket_reads(details=current)
    salt["ceph_rgw_bucket.update_bucket"] = Mock()
    monkeypatch.setattr(state, "__salt__", salt)
    result = state.replication_present("data", enabled=False)
    assert result["result"] is False
    assert "confirm_disable" in result["comment"]


def test_bucket_rate_limit_is_idempotent(monkeypatch):
    value = {
        "bucket_ratelimit": {
            "enabled": True,
            "max_read_ops": 1,
            "max_write_ops": 2,
            "max_read_bytes": 3,
            "max_write_bytes": 4,
        }
    }
    set_ = Mock()
    monkeypatch.setattr(
        state,
        "__salt__",
        {
            "ceph_rgw_bucket.get_rate_limit": Mock(return_value=envelope(value)),
            "ceph_rgw_bucket.set_rate_limit": set_,
        },
    )
    result = state.rate_limit_present("data.123", True, 1, 2, 3, 4)
    assert result["result"] is True
    set_.assert_not_called()


@pytest.mark.parametrize("status", [401, 403, 404, 429, 500, 503])
def test_lookup_failure_cannot_create_a_listed_bucket(monkeypatch, status):
    salt = bucket_reads()
    salt["ceph_rgw_bucket.get_bucket"].side_effect = CommandExecutionError(
        "Dashboard error", info={"status": status}
    )
    salt["ceph_rgw_bucket.create_bucket"] = Mock()
    monkeypatch.setattr(state, "__salt__", salt)
    assert state.present("data", "alice")["result"] is False
    salt["ceph_rgw_bucket.create_bucket"].assert_not_called()
    assert salt["ceph_rgw_bucket.list_buckets"].call_count == int(status == 404)


@pytest.mark.parametrize("policy", ['{"Statement":[]}', {"Statement": []}])
def test_policy_object_and_text_are_equivalent(monkeypatch, policy):
    salt = bucket_reads(details=bucket(bucket_policy=policy))
    monkeypatch.setattr(state, "__salt__", salt)
    result = state.policy_present("data", {"Statement": []})
    assert result["result"] is True
    assert not result["changes"]


@pytest.mark.parametrize("policy", [False, [], "[]", "malformed"])
def test_unexpected_policy_type_does_not_mean_absence(monkeypatch, policy):
    salt = bucket_reads(details=bucket(bucket_policy=policy))
    monkeypatch.setattr(state, "__salt__", salt)
    result = state.policy_present("data", {"Statement": []})
    assert result["result"] is False
    assert not result["changes"]


def test_null_policy_means_no_such_policy(monkeypatch):
    salt = bucket_reads(details=bucket(bucket_policy=None))
    monkeypatch.setattr(state, "__salt__", salt)
    monkeypatch.setattr(state, "__opts__", {"test": True})
    result = state.policy_present("data", {"Statement": []})
    assert result["result"] is None
    assert result["changes"]["old"] == {}


def test_encryption_single_rule_skips_full_bucket_read(monkeypatch):
    sse = {"SSEAlgorithm": "aws:kms", "KMSMasterKeyID": "archive"}
    value = {"Status": "Enabled", "Rule": {"ApplyServerSideEncryptionByDefault": sse}}
    read = Mock(return_value=envelope(value))
    monkeypatch.setattr(state, "__salt__", {"ceph_rgw_bucket.get_encryption": read})
    result = state.encryption_present("data", "kms", key_id="archive")
    assert result["result"] is True and not result["changes"]
    read.assert_called_once()


def test_encryption_never_disables_a_key_to_change_it(monkeypatch):
    read = Mock(return_value=envelope({"Status": "Enabled", "SSEAlgorithm": "AES256"}))
    monkeypatch.setattr(state, "__salt__", {"ceph_rgw_bucket.get_encryption": read})
    result = state.encryption_present("data", "kms", key_id="archive")
    assert result["result"] is False
    assert "PutBucketEncryption" in result["comment"]


def test_lifecycle_repeated_fields_and_empty_prefix_converge(monkeypatch):
    desired = {
        "Rules": [
            {
                "ID": "archive",
                "Filter": {"Prefix": ""},
                "Status": "Enabled",
                "Transition": [{"Days": 10, "StorageClass": "COLD"}],
                "Expiration": {"ExpiredObjectDeleteMarker": True},
            }
        ]
    }
    observed = {
        "ID": "archive",
        "Prefix": None,
        "Status": "Enabled",
        "Transition": {"Days": "10", "StorageClass": "COLD"},
        "Expiration": {"ExpiredObjectDeleteMarker": "true"},
    }
    getter = Mock(return_value=envelope({"LifecycleConfiguration": {"Rule": [observed]}}))
    monkeypatch.setattr(state, "__salt__", {"ceph_rgw_bucket.get_lifecycle": getter})
    result = state.lifecycle_present("data", desired)
    assert result["result"] is True and not result["changes"]


@pytest.mark.parametrize("bad", [[], "not-json", {"Rules": 1}, {"Rule": [], "Rules": []}])
def test_bad_lifecycle_read_blocks_the_write(monkeypatch, bad):
    getter = Mock(return_value=envelope(bad))
    monkeypatch.setattr(state, "__salt__", {"ceph_rgw_bucket.get_lifecycle": getter})
    result = state.lifecycle_present("data", {"Rules": [{"ID": "archive"}]})
    assert result["result"] is False


def test_notification_read_shape_and_default_events_are_idempotent(monkeypatch):
    topic = {"Id": "id", "Topic": "arn:aws:sns::1:events"}
    rule = {"Name": "suffix", "Value": ".gz"}
    observed = {
        **topic,
        "Event": ["s3:ObjectRemoved:*", "s3:ObjectCreated:*"],
        "Filter": {"S3Key": {"FilterRule": [rule]}},
    }
    desired = {**topic, "Filter": {"S3Key": {"FilterRules": [rule]}}}
    getter = Mock(return_value=envelope([observed]))
    monkeypatch.setattr(state, "__salt__", {"ceph_rgw_bucket.get_notifications": getter})
    result = state.notifications_present("data", {"TopicConfiguration": desired})
    assert result["result"] is True and not result["changes"]


@pytest.mark.parametrize(
    "observed",
    [
        [{"Id": "other", "Topic": "arn:aws:sns::1:logs"}],
        [{"Id": "id", "Topic": "arn:aws:sns::1:other"}],
        [{"Id": "no-topic"}],
        None,
    ],
)
def test_notification_merge_conflicts_fail_before_put(monkeypatch, observed):
    getter = Mock(return_value=envelope(observed))
    monkeypatch.setattr(state, "__salt__", {"ceph_rgw_bucket.get_notifications": getter})
    result = state.notifications_present("data", [{"Id": "id", "Topic": "arn:aws:sns::1:logs"}])
    assert result["result"] is False


def test_notification_absent_handles_native_lists(monkeypatch):
    getter = Mock(side_effect=[envelope([{"Id": "first"}, {"Id": "second"}]), envelope([])])
    delete = Mock(return_value=envelope(status=204))
    salt = {
        "ceph_rgw_bucket.get_notifications": getter,
        "ceph_rgw_bucket.delete_notification": delete,
    }
    monkeypatch.setattr(state, "__salt__", salt)
    result = state.notifications_absent("data", confirm=True)
    assert result["result"] is True
    assert [call.args[1] for call in delete.call_args_list] == ["first", "second"]


@pytest.mark.parametrize("second", ["one", "", "two&notification=", "a%20b", "id+1"])
def test_validate_all_notification_ids_before_first_delete(monkeypatch, second):
    getter = Mock(return_value=envelope([{"Id": "one"}, {"Id": second}]))
    monkeypatch.setattr(state, "__salt__", {"ceph_rgw_bucket.get_notifications": getter})
    assert state.notifications_absent("data", confirm=True)["result"] is False


def test_lock_normalizes_string_retention_without_an_update(monkeypatch):
    details = bucket(lock_enabled=True, lock_mode="governance", lock_retention_period_days="30")
    monkeypatch.setattr(state, "__salt__", bucket_reads(details=details))
    result = state.present(
        "data", "alice", lock_enabled=True, lock_mode="GOVERNANCE", lock_retention_period_days=30
    )
    assert result["result"] is True and not result["changes"]


def test_generated_rule_ids_do_not_cause_perpetual_drift(monkeypatch):
    rule = {"Status": "Enabled", "Prefix": "logs/", "Expiration": {"Days": 10}}
    named = {**rule, "ID": "keep"}
    observed = {"Rule": [named, {**rule, "ID": "generated"}]}
    read = Mock(return_value=envelope(observed))
    monkeypatch.setattr(state, "__salt__", {"ceph_rgw_bucket.get_lifecycle": read})
    result = state.lifecycle_present("data", {"Rules": [rule, named]})
    assert result["result"] is True and not result["changes"]
    monkeypatch.setattr(state, "__opts__", {"test": True})
    renamed = {**named, "ID": "wanted"}
    assert state.lifecycle_present("data", {"Rules": [rule, renamed]})["result"] is None
    assert state.lifecycle_present("data", {"Rules": [rule]})["result"] is None


def test_duplicate_lifecycle_ids_stop_before_writing():
    rule = {"ID": "duplicate", "Status": "Enabled", "Prefix": "logs/"}
    result = state.lifecycle_present("data", {"Rules": [rule, rule]})
    assert result["result"] is False
