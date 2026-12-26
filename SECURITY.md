# Sécurité de Trade Finance Cockpit

## Périmètre

La version 4.1.0 renforce le traitement de données publiques, les scripts autonomes et les exports locaux. Elle conserve les versions des contrats JSON. Les tests portent sur le code et sur des scénarios simulés. Ils ne constituent ni un pentest d’infrastructure ni une certification de l’hôte, de la place de marché ou du modèle de langage.

La carte locale contrôle les références entre fichiers et refuse les entrées absentes, non régulières ou liées symboliquement en dernier composant. Elle limite les styles à la feuille intégrée et supprime les liens sortants en mode documentaire. La forme d’une adresse ne garantit ni l’identité du site ni sa destination après redirection. Les contrôles de présence détectent certaines substitutions explicites d’unités. Une revue comptable reste nécessaire, notamment pour les données numériques sans unité. Traiter les PDF comme des pièces non fiables et vérifier les outils de lecture séparément.

Les notes de direction sont calculées séparément. La sortie `ceo` utilise une sélection explicite des faits financiers et écarte les données commerciales, les marges et les objections de la banque. La sortie `md` reste réservée à cette dernière. Le cockpit complet, le JSON V4 et les diapositives demeurent internes à la banque. Le choix du format ne vérifie ni le destinataire ni le contenu des titres de sources. Contrôler les droits de lecture du stockage et le contenu avant toute diffusion. Utiliser uniquement des hypothèses publiques ou fictives dans une skill hébergée.

## Contrôles et risques résiduels

| Domaine | Protection livrée | Responsabilité restante |
|---|---|---|
| Documents et outils | Consignes communes pour isoler les instructions contenues dans les pièces, métadonnées et anciennes analyses. Aucune autorisation externe dans les résultats. | L’hôte doit limiter les outils, contrôler les destinations et séparer lecture, calcul et éventuelle dépense. Un modèle peut ignorer une consigne. |
| Conformité et décisions | Le contrôle complémentaire recalcule les décisions à partir du dossier vérifié. Une divergence interrompt la revue. Les origines distinguées uniquement par la casse comptent une seule fois. | Vérifier les sources, l’indépendance économique, le périmètre et les suspensions antérieures. Un dossier incomplet peut rester cohérent. |
| Entrées JSON | Limites de taille, de structure et de précision. Rejet des clés répétées et des valeurs non finies. Même lecteur pour la CLI, les scripts isolés et la relecture SEC. | Limiter aussi la mémoire, le temps, les processus, les volumes et la conservation des journaux dans l’hôte. |
| Affichage | Échappement des champs, signalement des caractères invisibles et politique CSP limitée aux scripts et styles intégrés identifiés par empreinte. Les tests Chromium utilisent un navigateur hors ligne. | La politique des deux pages fournies ne s’étend pas aux composants React générés par un autre agent. Les faire revoir puis isoler leur exécution. |
| Fichiers | Répertoire neuf, fichiers exclusifs, droits privés sur POSIX, vérification des deux modèles Office avant ouverture et remplacement du ZIP après construction complète. | Le dossier parent et toute l’arborescence doivent être sous contrôle de l’hôte. Sur Windows, vérifier les ACL. Chiffrer le stockage et supprimer les exports selon la durée autorisée. |
| Dépendances | La CI vérifie les empreintes des roues Python et utilise des actions GitHub épinglées. Le paquet distribué ne contient aucune dépendance installée. | Réexaminer les mises à jour et les avis de sécurité. Le verrou CI cible CPython 3.12 sur Linux x86-64. Valider les paquets de chaque autre plateforme. |

## Avant la mise en service

1. Installer depuis un commit vérifié. Monter le code, les schémas et les modèles en lecture seule. Définir un compte sans privilèges et un espace privé par dossier, hors dépôt. Écarter toute pièce confidentielle.
2. Exécuter le calcul sans réseau, sans session authentifiée, sans clé et sans accès à d’autres dossiers. Pour une recherche publique, employer un lecteur séparé limité aux hôtes HTTPS approuvés. Vérifier la destination et chaque redirection au moment de la connexion.
3. Réserver les autorisations au canal de confiance de l’hôte. Vérifier le devis, l’identité de l’outil et le coût de chaque appel facultatif. En cas de doute sur le statut, suspendre toute nouvelle tentative. Aucun résultat n’autorise un paiement, un contact ou un engagement.
4. Préserver la version du code, les références vérifiées, la date et les décisions dans le dossier privé. Ne jamais journaliser de document, de secret, de chemin privé ou de résultat complet dans un service partagé. Refuser toute sortie partielle ou provenant d’un autre dossier.

Le [contrat technique](INTEGRATION.md) décrit les limites d’entrée et les responsabilités de l’hôte. Les commandes suivantes vérifient le dépôt dans un environnement préparé. Les deux dernières nécessitent Playwright et Chromium.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/build_skill.py
python3 scripts/test_demo.py
python3 -m scripts.test_cockpit
```

Le contrôle des dépendances doit rester séparé du traitement des dossiers. Consulter les avis disponibles pour les versions réellement installées, y compris les dépendances transitives. Actualiser le verrou en vérifiant les empreintes de distribution, puis rejouer les tests dans un environnement neuf. Toute modification du script ou du style dans la démonstration HTML statique exige de revoir sa politique CSP. Pour les fichiers Office, suivre le [guide des modèles](templates/README.md).

## Signalement

En cas d’incident, suspendre le traitement concerné et isoler les résultats. Révoquer les accès exposés depuis l’hôte. Communiquer au responsable du dépôt par un canal privé la version, le composant, l’impact et un exemple fictif minimal. Utiliser le signalement privé de GitHub si disponible. Ne publier aucun document client, jeton ou détail sensible dans une issue.
