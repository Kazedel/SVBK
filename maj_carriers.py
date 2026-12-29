"""Met à jour silverbacks_carriers.json avec les positions connues de Spansh."""
import json, re, time, urllib.request

FICHIER = "silverbacks_carriers.json"
API = "https://spansh.co.uk/api/stations/search"
DATE_INITIALE = "2026-12-29"  # positions saisies à la main à cette date
# Carriers pas encore dans le JSON : ajoutés dès que leur position est trouvée
ABSENTS = {"V6Q-T8W": "[SVBK] Serendipity (V6Q-T8W)\nPropriétaire : Canis Pugnax"}


def chercher(code):
    corps = json.dumps({"filters": {"name": {"value": code}}, "size": 10, "page": 0}).encode()
    req = urllib.request.Request(API, data=corps, headers={
        "Content-Type": "application/json", "User-Agent": "silverbacks-carriers"})
    with urllib.request.urlopen(req, timeout=30) as rep:
        resultats = json.load(rep).get("results", [])
    valides = [r for r in resultats if r.get("name") == code
               and all(r.get(k) is not None for k in
                       ("system_name", "system_x", "system_y", "system_z", "updated_at"))]
    return max(valides, key=lambda r: r["updated_at"], default=None)


def appliquer(marqueur, r):
    texte = marqueur["text"]
    m = re.search(r"\nMAJ : (\d{4}-\d{2}-\d{2})", texte)
    ancienne = m.group(1) if m else (DATE_INITIALE if "x" in marqueur else "")
    date = r["updated_at"][:10]
    if date <= ancienne:
        return False
    lignes = [l for l in texte.split("\n") if not l.startswith(("Système :", "MAJ :"))]
    lignes[1:1] = [f"Système : {r['system_name']}"]
    lignes.append(f"MAJ : {date}")
    marqueur.update(text="\n".join(lignes), x=r["system_x"], y=r["system_y"], z=r["system_z"])
    return True


def main():
    with open(FICHIER, encoding="utf-8") as f:
        data = json.load(f)
    codes = {}
    for m in data["markers"]:
        trouve = re.search(r"\(([A-Z0-9]{3}-[A-Z0-9]{3})\)", m["text"])
        if trouve:
            codes[trouve.group(1)] = m
    for code, texte in ABSENTS.items():
        codes.setdefault(code, {"pin": "carrier", "text": texte})

    erreurs = changes = 0
    for code, marqueur in codes.items():
        try:
            r = chercher(code)
        except Exception as e:
            print(f"{code} : erreur ({e})")
            erreurs += 1
            continue
        if r is None:
            print(f"{code} : introuvable")
        elif appliquer(marqueur, r):
            print(f"{code} : mis à jour -> {r['system_name']} ({r['updated_at'][:10]})")
            changes += 1
            if marqueur not in data["markers"]:
                data["markers"].append(marqueur)
        else:
            print(f"{code} : rien de plus récent ({r['updated_at'][:10]})")
        time.sleep(2)

    if changes:
        with open(FICHIER, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=3)
    print(f"{changes} mise(s) à jour, {erreurs} erreur(s)")
    if codes and erreurs == len(codes):
        raise SystemExit("Aucune requête n'a abouti")


if __name__ == "__main__":
    main()