"""Met à jour silverbacks_carriers.json avec les positions connues de Spansh."""
import json, os, re, time, urllib.parse, urllib.request

FICHIER = "silverbacks_carriers.json"
API = "https://spansh.co.uk/api/stations/search"
DATE_INITIALE = "2026-12-01"  # date supposée des positions sans ligne "MAJ"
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


def lire_inara():
    """inara.csv : immatriculation;AAAA-MM-JJ;système (relevés recopiés depuis Inara)."""
    releves = {}
    if os.path.exists("inara.csv"):
        with open("inara.csv", encoding="utf-8-sig") as f:
            for ligne in f:
                p = [c.strip() for c in ligne.split(";")]
                if len(p) == 3 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", p[1]):
                    releves[p[0].upper()] = (p[1], p[2])
    return releves


def coordonnees(systeme):
    url = "https://www.edsm.net/api-v1/system?" + urllib.parse.urlencode(
        {"systemName": systeme, "showCoordinates": 1})
    with urllib.request.urlopen(url, timeout=30) as rep:
        d = json.load(rep)
    return d["coords"] if d else None


def plus_recent(code, spansh, inara):
    if code not in inara or (spansh and spansh["updated_at"][:10] >= inara[code][0]):
        return spansh
    date, systeme = inara[code]
    c = coordonnees(systeme)
    if not c:
        print(f"{code} : système Inara inconnu d'EDSM ({systeme})")
        return spansh
    return {"system_name": systeme, "system_x": c["x"], "system_y": c["y"],
            "system_z": c["z"], "updated_at": date}


def appliquer(marqueur, r):
    texte = marqueur["text"]
    m = re.search(r"\nMAJ : (\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2})?)", texte)
    ancienne = m.group(1) if m else (DATE_INITIALE if "x" in marqueur else "")
    date = r["updated_at"][:16].replace("T", " ")
    if date <= ancienne:
        return False
    lignes = [l for l in texte.split("\n") if not not re.match(r"(Système|System|MAJ)\s*:", l)]
    lignes[1:1] = [f"Système : {r['system_name']}"]
    lignes.append(f"MAJ : {date}")
    marqueur.update(text="\n".join(lignes), x=r["system_x"], y=r["system_y"], z=r["system_z"])
    return True


def nettoyer(data):
    """Une seule ligne système par fiche et un seul marqueur par carrier."""
    avant = json.dumps(data, sort_keys=True)
    garder, autres = {}, []
    for m in data["markers"]:
        lignes, systemes = [], []
        for ligne in m["text"].split("\n"):
            s = re.match(r"(?:Système|System)\s*:\s*(.*)", ligne)
            if s:
                systemes.append(s.group(1))
            else:
                lignes.append(ligne)
        if systemes:
            # la ligne "Système" est celle qu'écrit le script, juste après le nom
            lignes.insert(1, f"Système : {systemes[0]}")
        m["text"] = "\n".join(lignes)
        code = re.search(r"\(([A-Z0-9]{3}-[A-Z0-9]{3})\)", m["text"])
        if not code:
            autres.append(m)
            continue
        date = lambda x: (re.findall(r"MAJ : ([\d :-]+)", x["text"]) or [""])[-1]
        ancien = garder.get(code.group(1))
        if ancien is None or date(m) >= date(ancien):
            garder[code.group(1)] = m
    data["markers"] = list(garder.values()) + autres
    return json.dumps(data, sort_keys=True) != avant


def ecrire_anglais(data):
    """Copie anglaise de la carte, régénérée à chaque exécution."""
    libelles = {"Système": "System", "Propriétaire": "Owner", "MAJ": "Updated"}
    copie = json.loads(json.dumps(data))
    for m in copie["markers"]:
        m["text"] = re.sub(r"(?m)^(Système|Propriétaire|MAJ)\s*:",
                           lambda t: libelles[t.group(1)] + ":", m["text"])
    with open(FICHIER.replace(".json", "_en.json"), "w", encoding="utf-8") as f:
        json.dump(copie, f, ensure_ascii=False, indent=3)


def main():
    with open(FICHIER, encoding="utf-8") as f:
        data = json.load(f)
    nettoye = nettoyer(data)
    codes = {}
    for m in data["markers"]:
        trouve = re.search(r"\(([A-Z0-9]{3}-[A-Z0-9]{3})\)", m["text"])
        if trouve:
            codes[trouve.group(1)] = m
    for code, texte in ABSENTS.items():
        codes.setdefault(code, {"pin": "carrier", "text": texte})

    inara = lire_inara()
    erreurs = changes = 0
    for code, marqueur in codes.items():
        try:
            r = chercher(code)
        except Exception as e:
            print(f"{code} : erreur Spansh ({e})")
            erreurs += 1
            r = None
        try:
            r = plus_recent(code, r, inara)
        except Exception as e:
            print(f"{code} : erreur ({e})")
            erreurs += 1
            continue
        if r is None:
            print(f"{code} : introuvable")
        elif appliquer(marqueur, r):
            print(f"{code} : mis à jour -> {r['system_name']} ({r['updated_at'][:16]})")
            changes += 1
            if marqueur not in data["markers"]:
                data["markers"].append(marqueur)
        else:
            print(f"{code} : rien de plus récent ({r['system_name']}, {r['updated_at'][:16]})")
        time.sleep(2)

    if changes or nettoye:
        with open(FICHIER, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=3)
    ecrire_anglais(data)
    print(f"{changes} mise(s) à jour, {erreurs} erreur(s)")
    if codes and erreurs == len(codes):
        raise SystemExit("Aucune requête n'a abouti")


if __name__ == "__main__":
    main()
