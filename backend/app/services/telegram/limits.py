# Telegram MTProto upload part size is 512 KiB.
MTPROTO_PART_BYTES = 512 * 1024

# Conservative fallback caps when server appConfig does not return explicit overrides.
DEFAULT_STANDARD_MAX_PARTS = 4000  # ~2,000 MiB (2.09 GB)
DEFAULT_PREMIUM_MAX_PARTS = 8000   # ~4,000 MiB (4.19 GB)


def compute_max_upload_bytes(
    *,
    is_premium: bool,
    app_config: dict[str, int | str | float | bool] | None = None,
) -> int:
    """Compute effective per-file Telegram upload limit from account premium status & appConfig."""
    key = "upload_max_fileparts_premium" if is_premium else "upload_max_fileparts_default"
    fallback_parts = DEFAULT_PREMIUM_MAX_PARTS if is_premium else DEFAULT_STANDARD_MAX_PARTS

    parts = fallback_parts
    if app_config and key in app_config:
        raw = app_config[key]
        if isinstance(raw, (int, float)) and raw > 0:
            parts = int(raw)

    return parts * MTPROTO_PART_BYTES
