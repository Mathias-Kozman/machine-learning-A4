"""Point d'entrée du projet : ouvrir ce fichier dans VS Code et cliquer sur Run.

1. installe les bibliothèques manquantes (au premier lancement) ;
2. télécharge les données et entraîne les modèles ;
3. ouvre l'application web dans le navigateur.
"""
import importlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REQUIREMENTS = ROOT / "requirements.txt"


def version_tuple(text):
    parts = []
    for piece in text.split("."):
        digits = "".join(c for c in piece if c.isdigit())
        parts.append(int(digits or 0))
    return tuple(parts)


def missing_requirements():
    """Bibliothèques absentes ou dont la version ne convient pas."""
    from importlib import metadata

    missing = []
    for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        operator = "==" if "==" in line else ">="
        name, wanted = line.split(operator)
        try:
            found = metadata.version(name)
        except metadata.PackageNotFoundError:
            missing.append(line)
            continue
        if operator == "==" and found != wanted:
            missing.append(line)
        elif operator == ">=" and version_tuple(found) < version_tuple(wanted):
            missing.append(line)
    return missing


def install_requirements():
    missing = missing_requirements()
    if not missing:
        return
    print(f"Installation des bibliothèques ({', '.join(missing)}).")
    print("Cela peut prendre quelques minutes la première fois...")
    command = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
               "-r", str(REQUIREMENTS)]
    if subprocess.call(command) != 0:
        sys.exit("L'installation a échoué : lisez le message de pip ci-dessus.")
    importlib.invalidate_caches()


def main():
    if sys.version_info < (3, 9):
        sys.exit("Python 3.9 est nécessaire (projet testé avec Python 3.9.6).")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # consoles Windows anciennes

    install_requirements()
    from merval_alert import config, pipeline

    try:
        pipeline.run()
    except (RuntimeError, ValueError) as error:
        if not (config.PATHS["artifacts"] / "report.json").exists():
            sys.exit(f"\nERREUR : {error}")
        print(f"\nERREUR : {error}\nOuverture des résultats du lancement précédent.")

    print("\nOuverture de l'application (Ctrl + C dans ce terminal pour l'arrêter).")
    try:
        subprocess.call([sys.executable, "-m", "streamlit", "run",
                         str(ROOT / "app" / "streamlit_app.py")], cwd=str(ROOT))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
