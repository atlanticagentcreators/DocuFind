from pathlib import Path


def read_txt(file_path):
    """
    Read a TXT document and return its text.
    """

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"Document not found: {file_path}"
        )

    if not file_path.is_file():
        raise ValueError(
            "The provided path is not a file."
        )

    if file_path.suffix.lower() != ".txt":
        raise ValueError(
            "This reader only supports TXT files."
        )

    encodings = [
        "utf-8-sig",
        "utf-16",
        "cp1252"
    ]

    for encoding in encodings:
        try:
            with open(
                file_path,
                "r",
                encoding=encoding
            ) as document:
                return document.read()

        except UnicodeError:
            continue

    raise ValueError(
        "Unable to identify a supported text encoding."
    )
