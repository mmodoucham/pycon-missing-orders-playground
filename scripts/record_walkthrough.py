"""Render the presenter fallback from completed runs of the shared Python engine."""

from html import escape
import json
from pathlib import Path
import sys

from build_site_manifest import write_atomic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smallteams.engine import run_json


def event(result: dict, kind: str) -> dict:
    return next(item for item in result["events"] if item["kind"] == kind)


def render(locale: str = "en") -> str:
    if locale not in ("en", "fr"):
        raise ValueError("Unsupported walkthrough language")
    catalog = json.loads((ROOT / "scenarios/catalog.json").read_bytes())["scenarios"]
    presets = {
        preset["id"]: preset
        for chapter in catalog for preset in chapter["presets"]
    }

    def record(name: str) -> dict:
        return json.loads(run_json(json.dumps(presets[name]["config"])))

    french_titles = {
        "monolith": "Une seule application", "modular": "Des modules internes",
        "worker": "Traitement en arrière-plan", "service": "Service d’ingestion indépendant",
    }
    french_routes = {
        "monolith": "L’application importe les données et affiche le rapport dans un même processus et un même déploiement.",
        "modular": "Un module d’import organise le code différemment. L’exécution reste dans le même processus et le même déploiement.",
        "worker": "Un traitement en arrière-plan prend les tâches d’import dans un processus séparé, déployé avec l’application.",
        "service": "Un service d’ingestion déployé séparément gère les imports et propose un contrat de lecture au rapport. La boutique A passe déjà par ce service.",
    }
    boundaries = []
    for name in ("monolith", "modular", "worker", "service"):
        result = record(name)
        route = event(result, "topology_selected")
        report = event(result, "contract_read")
        if locale == "fr":
            boundaries.append(
                f'<details><summary>{french_titles[name]}</summary>'
                f'<p>{french_routes[name]} La commande {escape(report["order_id"])} '
                f'a ajouté {report["details"]["total"]} unités.</p></details>'
            )
            continue
        boundaries.append(
            f'<details><summary>{escape(presets[name]["title"])}</summary>'
            f'<p>{escape(route["explanation"])} Order {escape(report["order_id"])} '
            f'contributed {report["details"]["total"]} units.</p></details>'
        )

    failure, daily = record("single-buffer"), record("daily")
    naive, safe = record("naive"), record("safe")
    order_amount = event(naive, "orders_saved")["details"]["total"]
    naive_total, safe_total = naive["report"]["total"], safe["report"]["total"]
    recovery_config = next(ch["config"] for ch in catalog if ch["id"] == "recovery")
    recovery = json.loads(run_json(json.dumps(recovery_config)))
    repaired = event(recovery, "report_reconciled")["details"]
    verified = event(recovery, "scheduled_import_verified")["details"]
    if not (repaired["matches"] and verified["matches"]):
        raise ValueError("Cannot record a successful reconciliation from a failed recovery")
    coverage = recovery["coverage"]

    if locale == "fr":
        failure_event = event(failure, "allocation_failed")["details"]
        return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Parcours enregistré · Missing Orders Lab</title>
<style>
body {{ max-width: 44rem; margin: auto; padding: 1rem; color: #142b49; font: 1.1rem/1.5 system-ui,sans-serif }}
section {{ margin-block: 2rem }} summary,label {{ cursor: pointer }} details, label {{ padding-block: .3rem }}
fieldset {{ border: 1px solid #8995a3 }} #retry-result {{ display: none }}
fieldset:has(input:checked) #retry-result {{ display: block }}
</style></head><body><main>
<nav aria-label="Langue"><a href="recorded.html" lang="en">English</a> · <a href="recorded-fr.html" lang="fr" aria-current="page">Français</a></nav>
<h1>Parcours enregistré</h1><p>Ces résultats fictifs proviennent des simulations Python du labo.</p>
<section><h2>Où séparer le système ?</h2><p>Quelle organisation déplace l’exécution dans un autre processus ?
Laquelle permet de déployer l’ingestion séparément ? Choisissez une organisation pour suivre la même commande.</p>
{"".join(boundaries)}</section>
<section><h2>L’import trop volumineux</h2><p>Le tampon de 30 jours a dépassé la mémoire disponible.
L’allocation simulée demande {failure_event["requested"]} unités pour une limite de {failure_event["budget"]}.</p>
<p>Prédisez si un import jour par jour tiendra en mémoire.</p>
<details><summary>Voir les lots d’un jour</summary><p>Le pic de mémoire était de {daily["resources"]["memory_peak"]}
unités simulées. L’import s’est terminé avec {daily["report"]["order_count"]} commandes distinctes.</p></details></section>
<section><h2>La commande reçue deux fois</h2><p>La première écriture a enregistré {order_amount} unités.
L’accusé de réception a été perdu et la file a transmis la même commande à nouveau.</p>
<fieldset><legend>Choisissez une prédiction pour afficher les totaux enregistrés</legend>
<label><input type="radio" name="vote"> Prédire {safe_total} unités</label>
<label><input type="radio" name="vote"> Prédire {naive_total} unités</label>
<div id="retry-result"><p>L’accumulation naïve a compté {naive_total} unités après la seconde réception.</p>
<p>Les écritures versionnées ont compté {safe_total} unités après la seconde réception.</p></div></fieldset></section>
<section><h2>Exemple de rétablissement</h2><p>Les écritures versionnées ont d’abord été activées.
La correction a relancé l’import du {escape(event(recovery, "gap_replayed")["date"])}, recalculé les totaux et comparé
{repaired["reported_total"]} unités aux données de la source.</p><p>L’import planifié suivant a confirmé
{verified["reported_total"]} unités et {len(coverage["checked"])} dates vérifiées sur {len(coverage["expected"])}.</p></section>
<a href="./">Revenir au labo interactif</a></main></body></html>
"""

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Recorded walkthrough · Missing Orders Lab</title>
<style>
body {{ max-width: 44rem; margin: auto; padding: 1rem; color: #142b49; font: 1.1rem/1.5 system-ui,sans-serif }}
section {{ margin-block: 2rem }} summary,label {{ cursor: pointer }} details, label {{ padding-block: .3rem }}
fieldset {{ border: 1px solid #8995a3 }} #retry-result {{ display: none }}
fieldset:has(input:checked) #retry-result {{ display: block }}
</style></head><body><main><nav aria-label="Language"><a href="recorded.html" lang="en" aria-current="page">English</a> · <a href="recorded-fr.html" lang="fr">Français</a></nav><h1>Recorded walkthrough</h1>
<p>These synthetic results were recorded from the lab’s Python simulations.</p>
<section><h2>Find the boundary</h2><p>Which design moves execution into another process?
Which gives ingestion its own release? Choose a design to follow the same order.</p>
{"".join(boundaries)}</section>
<section><h2>The oversized import</h2><p>The 30-day buffer failed. {escape(failure["reason"])}</p>
<p>Predict whether fetching one day at a time will fit.</p>
<details><summary>Reveal the one-day chunks</summary><p>Peak memory was {daily["resources"]["memory_peak"]}
modeled units. The import completed with {daily["report"]["order_count"]} logical orders.</p></details></section>
<section><h2>The repeated order</h2><p>The first write saved {order_amount} units.
The acknowledgement was lost and the queue delivered the same order again.</p>
<fieldset><legend>Commit a prediction to reveal the recorded totals</legend>
<label><input type="radio" name="vote"> Predict {safe_total} units</label>
<label><input type="radio" name="vote"> Predict {naive_total} units</label>
<div id="retry-result"><p>Naive accumulation counted {naive_total} units after redelivery.</p>
<p>Versioned writes counted {safe_total} units after redelivery.</p></div></fieldset></section>
<section><h2>Illustrative recovery</h2><p>Versioned writes were enabled first. The repair replayed
{escape(event(recovery, "gap_replayed")["date"])}, rebuilt the totals and reconciled {repaired["reported_total"]}
units against the source.</p><p>The next scheduled import verified {verified["reported_total"]} units and
{len(coverage["checked"])} of {len(coverage["expected"])} dates checked.</p></section>
<a href="./">Return to the interactive lab</a></main></body></html>
"""


if __name__ == "__main__":
    write_atomic(ROOT / "web/public/recorded.html", render().encode("utf-8"))
    write_atomic(ROOT / "web/public/recorded-fr.html", render("fr").encode("utf-8"))
