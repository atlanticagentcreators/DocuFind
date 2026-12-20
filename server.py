
from flask import (
    Flask, render_template, request,
    redirect, url_for, flash, jsonify
)
from werkzeug.utils import secure_filename
from pathlib import Path
import shutil
import re

app = Flask(__name__)
app.secret_key = "change-this-before-commercial-use"

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_FOLDER = BASE_DIR / "uploads"

UPLOAD_FOLDER.mkdir(exist_ok=True)

app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024


STOP_WORDS = {
    "the", "a", "an", "is", "are", "was", "were",
    "what", "when", "where", "who", "how", "why",
    "which", "can", "could", "would", "should",
    "do", "does", "did", "my", "your", "our",
    "their", "in", "on", "at", "to", "of", "for",
    "and", "or", "about", "from", "with", "me",
    "please", "tell", "show", "find", "they",
    "them", "it", "this", "that", "every"
}


def safe_storage_path(relative_path):
    relative_path = relative_path.replace("\\", "/")
    path = Path(relative_path)

    if not relative_path or path.is_absolute():
        return None

    if any(part in ("..", ".", "") for part in path.parts):
        return None

    destination = (UPLOAD_FOLDER / path).resolve()

    try:
        destination.relative_to(UPLOAD_FOLDER.resolve())
    except ValueError:
        return None

    return destination


def get_words(text):
    words = re.findall(r"[a-zA-Z0-9]+", text.lower())

    return {
        word for word in words
        if word not in STOP_WORDS and len(word) > 1
    }


def read_text_file(file_path):
    try:
        return file_path.read_text(
            encoding="utf-8-sig",
            errors="replace"
        )
    except OSError as error:
        print("FILE READ ERROR:", file_path, error)
        return ""


def search_documents(question):
    question_words = get_words(question)

    print("\n========== DOCUFIND SEARCH ==========")
    print("Question:", question)
    print("Question words:", question_words)

    text_files = [
        path for path in UPLOAD_FOLDER.rglob("*")
        if path.is_file() and path.suffix.lower() == ".txt"
    ]

    print("TXT files found:", len(text_files))

    matches = []

    for file_path in text_files:
        content = read_text_file(file_path)

        if not content.strip():
            print("EMPTY FILE:", file_path)
            continue

        relative_name = file_path.relative_to(
            UPLOAD_FOLDER
        ).as_posix()

        print("Reading:", relative_name)

        # Search paragraphs and individual lines.
        sections = re.split(r"[\n\r]+", content)

        for section in sections:
            section = section.strip()

            if not section:
                continue

            section_words = get_words(section)
            matched_words = question_words.intersection(
                section_words
            )

            if not matched_words:
                continue

            score = len(matched_words) / max(
                len(question_words), 1
            )

            print(
                "MATCH:",
                relative_name,
                "| Score:",
                round(score, 2),
                "| Words:",
                matched_words
            )

            matches.append({
                "text": section,
                "filename": relative_name,
                "score": score
            })

    # Remove duplicate matching sentences.
    unique_matches = []
    seen = set()

    for match in matches:
        key = (
            match["filename"],
            match["text"].lower()
        )

        if key not in seen:
            seen.add(key)
            unique_matches.append(match)

    unique_matches.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    print("Total matches:", len(unique_matches))
    print("=====================================\n")

    return question_words, unique_matches, len(text_files)


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/documents")
def documents():
    files = []
    folders = set()

    for file_path in UPLOAD_FOLDER.rglob("*"):
        if file_path.is_file():
            relative = file_path.relative_to(
                UPLOAD_FOLDER
            ).as_posix()

            files.append(relative)

            parent = Path(relative).parent

            while str(parent) != ".":
                folders.add(parent.as_posix())
                parent = parent.parent

    return render_template(
        "documents.html",
        files=sorted(files),
        folders=sorted(folders)
    )


@app.route("/chat")
def chat():
    return render_template("chat.html")


@app.route("/upload", methods=["POST"])
def upload():
    uploaded_files = request.files.getlist("files")
    saved_count = 0

    for uploaded_file in uploaded_files:
        original_name = uploaded_file.filename

        if not original_name:
            continue

        original_name = original_name.replace("\\", "/")
        parts = original_name.split("/")

        if any(part in ("..", ".") for part in parts):
            continue

        safe_parts = [
            secure_filename(part) for part in parts
        ]

        if not safe_parts or any(not part for part in safe_parts):
            continue

        destination = safe_storage_path(
            "/".join(safe_parts)
        )

        if destination is None:
            continue

        destination.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        if destination.exists():
            stem = destination.stem
            suffix = destination.suffix
            counter = 1

            while destination.exists():
                destination = destination.with_name(
                    f"{stem}_{counter}{suffix}"
                )
                counter += 1

        uploaded_file.save(destination)
        saved_count += 1

    flash(f"{saved_count} file(s) uploaded successfully.")
    return redirect(url_for("documents"))


@app.route("/delete", methods=["POST"])
def delete():
    relative_path = request.form.get("path", "")
    item_type = request.form.get("item_type", "")

    target = safe_storage_path(relative_path)

    if target is None or not target.exists():
        flash("The selected item could not be found.")
        return redirect(url_for("documents"))

    if item_type == "file" and target.is_file():
        target.unlink()
        flash("File deleted.")

    elif item_type == "folder" and target.is_dir():
        shutil.rmtree(target)
        flash("Folder and its contents deleted.")

    else:
        flash("Invalid deletion request.")

    return redirect(url_for("documents"))


@app.route("/ask", methods=["POST"])
def ask():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "answer": "I could not read your question.",
            "sources": []
        }), 400

    question = str(data.get("question", "")).strip()

    if not question:
        return jsonify({
            "answer": "Please enter a question.",
            "sources": []
        }), 400

    if len(question) > 1000:
        return jsonify({
            "answer": "Please shorten your question.",
            "sources": []
        }), 400

    question_words, matches, file_count = search_documents(
        question
    )

    if not question_words:
        return jsonify({
            "answer": "Please enter a question about your documents.",
            "sources": []
        })

    if file_count == 0:
        return jsonify({
            "answer": (
                "I could not find any TXT files in the upload storage. "
                "Please upload a TXT document first."
            ),
            "sources": []
        })

    # Accept a result when at least one meaningful question
    # word matches, or when a phrase appears in the document.
    if not matches:
        return jsonify({
            "answer": (
                "I searched your uploaded TXT documents but "
                "could not find matching information."
            ),
            "sources": []
        })

    best_matches = matches[:3]

    answer_parts = [
        "Here is the information I found in your documents:"
    ]

    sources = []

    for match in best_matches:
        answer_parts.append(match["text"])

        sources.append({
            "filename": match["filename"]
        })

    return jsonify({
        "answer": "\n\n".join(answer_parts),
        "sources": sources
    })


@app.errorhandler(413)
def file_too_large(error):
    flash(" The Server is having a problem processing your respected files/documents.Upload too large. The current limit is 50 MB.")
    return redirect(url_for("documents"))


if __name__ == "__main__":
    app.run(debug=True)

