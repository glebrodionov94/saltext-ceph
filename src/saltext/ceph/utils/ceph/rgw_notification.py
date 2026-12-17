"""Translate Dashboard notification reads and Salt declarations to RGW S3 XML."""

import xml.etree.ElementTree as ET
from collections.abc import Mapping

from saltext.ceph.utils.ceph import rgw_common as common
from saltext.ceph.utils.ceph import rgw_state
from saltext.ceph.utils.ceph.errors import ConfigurationError

_DEFAULT_EVENTS = ["s3:ObjectCreated:*", "s3:ObjectRemoved:*"]
_FILTERS = {"S3Key", "S3Metadata", "S3Tags"}


def _one(value, names, default=None):
    keys = [key for key in names if key in value]
    if len(keys) > 1:
        raise ConfigurationError(f"Conflicting notification fields for {names[0]}.")
    return value[keys[0]] if keys else default


def _items(value):
    return value if isinstance(value, list) else [value]


def _filters(value):
    if not isinstance(value, Mapping) or set(value) - _FILTERS - {"Key"}:
        raise ConfigurationError("Unsupported RGW notification filter.")
    result = {}
    for kind, body in value.items():
        kind = "S3Key" if kind == "Key" else kind
        if (
            kind in result
            or not isinstance(body, Mapping)
            or set(body)
            not in (
                {"FilterRule"},
                {"FilterRules"},
            )
        ):
            raise ConfigurationError("Expected one FilterRule or FilterRules field.")
        rules = _items(_one(body, ("FilterRule", "FilterRules")))
        if not rules:
            raise ConfigurationError("Notification filter rules must not be empty.")
        names = set()
        for rule in rules:
            if not isinstance(rule, Mapping) or set(rule) != {"Name", "Value"}:
                raise ConfigurationError("Expected Name and Value in each notification filter.")
            name = common.name(rule["Name"], "filter name")
            common.text(rule["Value"], "filter value")
            if kind == "S3Key" and (name in names or name not in ("prefix", "suffix", "regex")):
                raise ConfigurationError("Invalid or duplicate S3Key filter rule.")
            names.add(name)
        result[kind] = {"FilterRule": rules}
    return result


def _topic(item):
    allowed = {"Id", "Topic", "TopicArn", "Event", "Events", "Filter"}
    if not isinstance(item, Mapping) or set(item) - allowed:
        raise ConfigurationError("Unexpected fields in RGW TopicConfiguration.")
    identifier = common.name(item.get("Id"), "notification Id")
    arn = common.name(_one(item, ("Topic", "TopicArn")), "notification Topic")
    events = _items(_one(item, ("Event", "Events"), _DEFAULT_EVENTS))
    if not events:
        raise ConfigurationError("Omit Event for RGW defaults or provide explicit events.")
    topic = {"Id": identifier, "Topic": arn, "Event": common.string_list(events, "Event")}
    if "Filter" in item:
        filters = _filters(item["Filter"])
        if filters:
            topic["Filter"] = filters
    return topic


def topics(value):
    """Normalize native GET lists, singular XML-derived fields and SDK-style aliases."""
    value = rgw_state.json_value(value, "notification")
    if isinstance(value, Mapping) and set(value) == {"NotificationConfiguration"}:
        value = value["NotificationConfiguration"]
    if isinstance(value, Mapping):
        if not value:
            return []
        if set(value) not in ({"TopicConfiguration"}, {"TopicConfigurations"}):
            raise ConfigurationError("Expected only RGW TopicConfiguration entries.")
        value = _items(_one(value, ("TopicConfiguration", "TopicConfigurations")))
    if not isinstance(value, list):
        raise ConfigurationError("Expected a list of RGW notifications.")
    result = [_topic(item) for item in value]
    if len({item["Id"] for item in result}) != len(result):
        raise ConfigurationError("Duplicate RGW notification IDs.")
    return result


def deletion_id(value):
    """The Dashboard embeds this ID directly in the RGW query string."""
    value = common.name(value, "notification_id")
    if value != value.strip() or any(char in value for char in "&=#+%?"):
        raise ConfigurationError("Dashboard cannot safely forward this notification ID.")
    return value


def _parse_xml(value):
    if len(value.encode("utf-8")) > 1024 * 1024 or "<!" in value:
        raise ConfigurationError("Unsupported notification XML.")
    try:
        root = ET.fromstring(value)
    except (ValueError, ET.ParseError):
        raise ConfigurationError("Invalid notification XML.") from None

    def unpack(node, depth=0):
        if depth > 7 or node.attrib or (node.tail or "").strip():
            raise ConfigurationError("Unsupported notification XML structure.")
        if len(node) == 0:
            return node.text or ""
        if (node.text or "").strip():
            raise ConfigurationError("Unexpected notification XML content.")
        result = {}
        for child in node:
            key = child.tag.removeprefix("{http://s3.amazonaws.com/doc/2006-03-01/}")
            if key in ("TopicConfiguration", "Event", "FilterRule"):
                result.setdefault(key, []).append(unpack(child, depth + 1))
            elif key in result:
                raise ConfigurationError("Duplicate notification XML field.")
            else:
                result[key] = unpack(child, depth + 1)
        return result

    tag = root.tag.removeprefix("{http://s3.amazonaws.com/doc/2006-03-01/}")
    if tag != "NotificationConfiguration":
        raise ConfigurationError("Expected a NotificationConfiguration document.")
    content = unpack(root)
    return {} if isinstance(content, str) and not content.strip() else content


def xml(value, confirm_delete):
    """Encode repeated singular elements, including the guarded empty S3 PUT."""
    if isinstance(value, str) and value.lstrip().startswith("<"):
        value = _parse_xml(value)
    entries = topics(value)
    if not entries:
        common.confirm(confirm_delete)
        # Dashboard's special '{}' branch omits the required notification ID.
        return "<NotificationConfiguration></NotificationConfiguration>"
    root = ET.Element("NotificationConfiguration")
    for item in entries:
        topic = ET.SubElement(root, "TopicConfiguration")
        ET.SubElement(topic, "Id").text = item["Id"]
        ET.SubElement(topic, "Topic").text = item["Topic"]
        for event in item["Event"]:
            ET.SubElement(topic, "Event").text = event
        if "Filter" in item:
            filters = ET.SubElement(topic, "Filter")
            for kind, rule_set in item["Filter"].items():
                group = ET.SubElement(filters, kind)
                for rule in rule_set["FilterRule"]:
                    child = ET.SubElement(group, "FilterRule")
                    ET.SubElement(child, "Name").text = rule["Name"]
                    ET.SubElement(child, "Value").text = rule["Value"]
    return common.text(ET.tostring(root, encoding="unicode"), "notification", max_length=1024**2)
