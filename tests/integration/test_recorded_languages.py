from pathlib import Path


def test_recorded_walkthrough_supports_french_without_changing_results(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    from record_walkthrough import render

    french = render("fr")
    assert '<html lang="fr">' in french
    assert "Parcours enregistré" in french
    assert "300 unités pour une limite de 100" in french
    assert "300 commandes" in french
    assert "L’accumulation naïve a compté 50 unités" in french
    assert "Les écritures versionnées ont compté 25 unités" in french
    assert 'id="retry-result"' in french
    assert 'fieldset:has(input:checked) #retry-result' in french
    assert 'href="recorded.html"' in french
    assert 'href="recorded-fr.html"' in render()
