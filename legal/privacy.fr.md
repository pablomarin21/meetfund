# Politique de confidentialité

_Dernière mise à jour : {{updated}}_

Cette politique explique comment MeetFund ({{site}}) utilise les données personnelles. MeetFund n’a ni cookies, ni mesure d’audience, ni publicité, ni traceurs. Naviguer ne demande aucune donnée ; pour publier un profil, vous devez remplir les champs obligatoires.

## Responsable du traitement

Le responsable est {{owner}} (NIF/CIF {{id}}), {{address}}. Pour toute demande concernant vos données, écrivez à [{{email}}](mailto:{{email}}). Nous appliquons le RGPD et le droit espagnol (LOPDGDD et LSSI-CE).

## Données utilisées

- Profil de startup : nom de la startup, site web, accroche, description, secteur, pays, ville, année de création, taille de l’équipe, stade, montant recherché et levé, traction, lien du deck, nom, fonction et e-mail du fondateur, lien d’agenda, lien LinkedIn et langue de la page, plus l’icône de votre site, que notre serveur enregistre comme logo.
- Profil d’investisseur : nom, société ou fonds, type, secteurs, stades, régions, ticket minimum et maximum, thèse, pays et site web, plus des coordonnées privées (e-mail, lien d’agenda ou LinkedIn ; au moins une). Si vous revendiquez un investisseur de la base de données des levées, lequel aussi ; il n’apparaît comme le vôtre qu’une fois un e-mail confirmé sur le domaine de son site.
- Demandes de contact : quelle startup a contacté quel investisseur, le message facultatif, le statut et les dates.
- E-mails : à la publication, l’adresse du profil reçoit un e-mail de bienvenue avec votre lien privé ; l’ouvrir confirme l’adresse. Si vous demandez à récupérer votre lien, chaque profil avec cette adresse en reçoit un nouveau, qui expire au bout d’une heure. Seules les adresses confirmées reçoivent des avis de demandes de contact (nouvelles, acceptées ou refusées), chacun avec un lien de désinscription en un clic, et jamais plus de 6 e-mails par jour. L’avis d’une demande acceptée transmet au fondateur les coordonnées fournies par l’investisseur.
- Connexion avec Google (facultative) : Google nous transmet l’e-mail, le nom et l’identifiant de votre compte. Le nom et l’e-mail servent seulement à pré-remplir le formulaire. L’identifiant, jamais affiché, relie seulement vos profils à ce compte, pour les ouvrir en vous connectant, y compris ceux dont l’e-mail est garanti par Google, alors considéré comme confirmé.
- Badge « Domaine vérifié » : affiché si vous avez confirmé un e-mail du domaine du site de la startup ou si vous vous êtes connecté avec un compte Google Workspace de ce domaine, alors aussi relié au profil de la startup.
- Code anti-abus : un hachage salé et irréversible de votre adresse IP (en IPv6, de ses 64 premiers bits), jamais l’IP elle-même. Il est enregistré avec les profils que votre connexion publie ou signale, et dans un journal d’actions (signalements, e-mails affichés) servant aux limites quotidiennes.

## Finalités et bases légales

- Profils, demandes de contact, e-mails de bienvenue et connexion avec Google : fournir le service que vous demandez (art. 6.1.b RGPD).
- Avis : votre consentement, donné en confirmant votre adresse et révocable à tout moment avec le lien de chaque avis (art. 6.1.a RGPD).
- Code anti-abus et journaux : notre intérêt légitime à empêcher le spam, les faux profils et la collecte massive d’e-mails, et à vérifier leur remise (art. 6.1.f RGPD).

## La base de données des levées

Elle recense les levées de fonds de startups rapportées par la presse et leurs investisseurs : surtout des sociétés, mais aussi quelques business angels individuels. Pour eux, comme l’exige l’art. 14 RGPD :

- Données : votre nom et les levées où la presse vous a cité comme investisseur.
- Source : articles publics d’EU-Startups, TechCrunch, Crunchbase News, AlleyWatch, LatamList, TechCabal, Inc42, BetaKit, Startup Daily, Wamda, Entrackr, El Referente, Maddyness et Startupticker, liés depuis chaque levée.
- Traitement : un modèle d’IA (Claude, d’Anthropic, États-Unis) lit ces articles et en extrait les données de chaque levée. À partir du seul nom, le même modèle distingue aussi les business angels (des personnes) des sociétés, pour les signaler dans la vue Investisseurs. Nous ne conservons que ces données, jamais le texte des articles.
- Finalité et base légale : un registre gratuit et public des levées, fondé sur notre intérêt légitime, et celui du public, à accéder aux informations déjà publiées (art. 6.1.f RGPD).
- Destinataires : tout le monde ; la liste complète est téléchargeable (rounds.json).
- Conservation : tant que MeetFund est en ligne, sauf correction ou suppression de l’entrée.

Informer chaque personne exigerait des efforts disproportionnés (art. 14.5.b RGPD). Pour corriger vos données ou vous opposer à leur utilisation, écrivez à [{{email}}](mailto:{{email}}) en indiquant la levée.

## Qui voit quoi

- Tout le monde : la base des levées, les profils de startup sauf l’e-mail et la partie publique des profils d’investisseur.
- L’e-mail du fondateur : les visiteurs qui cliquent pour le voir (un profil à la fois, avec une limite quotidienne par connexion) et les investisseurs que la startup contacte.
- Les coordonnées d’un investisseur : le titulaire du profil et les startups dont il a accepté la demande (sur le site et dans l’avis par e-mail).
- Une demande de contact : la startup et l’investisseur concernés.
- Tout le reste (clés, identifiant Google, codes et journaux) : seulement MeetFund et ses prestataires.

## Prestataires et transferts internationaux

- GitHub, Inc. (États-Unis) héberge le site ; pour servir les pages, il traite les adresses IP des visiteurs dans ses journaux de serveur (notre intérêt légitime, art. 6.1.f RGPD). [Déclaration de confidentialité](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).
- Supabase, Inc. exploite la base de données et l’API dans l’UE (Irlande, AWS eu-west-1). [Politique de confidentialité](https://supabase.com/privacy).
- {{mailer}}
- Google LLC (États-Unis) fournit « Se connecter avec Google », selon ses propres [règles de confidentialité](https://policies.google.com/privacy).
- Anthropic, PBC (États-Unis) exploite Claude, le modèle d’IA qui lit les articles de presse de la base de données des levées ; il ne reçoit jamais ce que vous écrivez dans les formulaires. [Politique de confidentialité](https://www.anthropic.com/legal/privacy).

Les transferts vers GitHub et Google reposent sur le cadre de protection des données UE–États-Unis (Data Privacy Framework) ; ceux vers les autres prestataires hors de l’Espace économique européen, sur les clauses contractuelles types de la Commission européenne.

## Durées de conservation

- Profils, logo et codes compris : jusqu’à ce que vous les supprimiez ou que nous les retirions.
- Demandes de contact : supprimées avec le profil de la startup ou de l’investisseur.
- Journal des e-mails (type, objet, statut, date et code irréversible de l’adresse, jamais l’adresse) : 90 jours maximum.
- Journal des actions : 2 jours.
- Sauvegardes techniques : les données supprimées peuvent y subsister un temps limité.

## Vos droits

Vous pouvez demander l’accès, la rectification, l’effacement, la limitation et la portabilité de vos données, vous opposer aux traitements fondés sur l’intérêt légitime et retirer votre consentement à tout moment, sans effet sur le passé. Votre lien privé vous permet de modifier ou supprimer votre profil, et chaque avis contient un lien de désinscription. Pour le reste, écrivez à [{{email}}](mailto:{{email}}) ; nous répondons sous un mois et pouvons vous demander de prouver que les données sont les vôtres. Vous pouvez aussi saisir l’Agence espagnole de protection des données (AEPD), [www.aepd.es](https://www.aepd.es), ou l’autorité de votre pays.

## Décisions automatisées

Nous n’en prenons aucune ayant des effets juridiques ou d’importance similaire. « Mise en relation » suggère seulement des profils qui pourraient convenir ; vous décidez qui contacter. Tout visiteur peut signaler un profil, et 5 signalements le masquent automatiquement ; sur demande, une personne l’examinera.

## Cookies et stockage local

MeetFund n’utilise aucun cookie. Les polices et images viennent de MeetFund lui-même, et les pages publiques n’envoient rien à des tiers ; le script de Google ne se charge que si vous cliquez sur « Se connecter avec Google ». Le stockage local de votre navigateur conserve :

- votre langue ;
- votre choix « investisseur » ou « startup » ;
- vos filtres dans « Mise en relation » ;
- les clés privées de vos propres profils sur cet appareil, pour rester connecté.

Vous pouvez l’effacer dans votre navigateur ; il vous faudra alors votre lien privé pour ouvrir votre profil.

## Mineurs

MeetFund est destiné à un usage professionnel et ne s’adresse pas aux moins de 18 ans.

## Sécurité

Nous n’enregistrons qu’un hachage de votre lien privé, et toutes les connexions passent par HTTPS. Votre lien privé et les liens de nos e-mails fonctionnent comme un mot de passe : qui les détient peut gérer votre profil. En cas de fuite, « Se déconnecter partout » crée un nouveau lien privé et désactive l’ancien partout, e-mails compris.

## Modifications de cette politique

Nous mettrons cette politique à jour si MeetFund ou la loi changent. La date en haut indique la dernière version, et les changements importants seront annoncés sur le site.
