import libtorrent as lt


classes = {
    "torrent_info": (
        "info_hashes",
        "files",
        "layout",
        "name",
        "is_valid",
        "num_files",
    ),
    "info_hash_t": (
        "has_v1",
        "has_v2",
        "v1",
        "v2",
    ),
    "file_storage": (
        "num_files",
        "file_path",
        "file_size",
        "file_flags",
        "pad_file_at",
        "symlink",
        "flag_symlink",
    ),
    "add_torrent_params": (
        "ti",
        "info_hashes",
        "save_path",
        "flags",
        "file_priorities",
    ),
    "torrent_flags": (
        "paused",
        "auto_managed",
        "upload_mode",
        "default_dont_download",
        "duplicate_is_error",
    ),
}


for class_name, attributes in classes.items():
    cls = getattr(lt, class_name, None)

    print(f"\n{class_name}:")

    if cls is None:
        print("  unavailable")
        continue

    for attribute in attributes:
        print(
            f"  {attribute}: "
            f"{hasattr(cls, attribute)}"
        )