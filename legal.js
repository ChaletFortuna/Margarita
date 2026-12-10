/* ============================================================
   NUMÉRO D'ENREGISTREMENT DU MEUBLÉ DE TOURISME (loi Le Meur)
   Écrivez le numéro entre les guillemets dès qu'il est délivré,
   par exemple : const REG_NO = '0601100000000';
   Il s'affiche alors automatiquement dans le pied de page,
   la section réservation et les mentions légales.
   Tant qu'il est vide, ces lignes restent masquées.
   ============================================================ */
const REG_NO = '';

document.querySelectorAll('.reg-no').forEach(e => { e.textContent = REG_NO; });
document.querySelectorAll('.reg-line').forEach(e => { e.hidden = !REG_NO; });
