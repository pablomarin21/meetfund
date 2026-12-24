# Política de privacidad

_Última actualización: {{updated}}_

Esta política explica cómo usa MeetFund ({{site}}) los datos personales. MeetFund no tiene cookies, analítica, publicidad ni rastreadores. Navegar no requiere datos; para publicar un perfil, debes rellenar los campos obligatorios.

## Quién es el responsable

El responsable es {{owner}} (NIF/CIF {{id}}), {{address}}. Para cualquier solicitud sobre tus datos, escribe a [{{email}}](mailto:{{email}}). Aplicamos el RGPD y la normativa española (LOPDGDD y LSSI-CE).

## Qué datos usamos

- Perfil de startup: nombre de la startup, web, frase de presentación, descripción, sector, país, ciudad, año de fundación, tamaño del equipo, fase, importe buscado y levantado, tracción, enlace al deck, nombre, cargo y email del fundador, enlace al calendario, enlace a LinkedIn e idioma de la página, además del icono de tu web, que nuestro servidor guarda como logotipo.
- Perfil de inversor: nombre, fondo o empresa, tipo, sectores, fases, regiones, ticket mínimo y máximo, tesis, país y web, más datos de contacto privados (email, enlace al calendario o LinkedIn; al menos uno). Si reclamas un inversor de la base de datos de rondas, también cuál; solo se muestra como tuyo cuando confirmas un email del dominio de su web.
- Solicitudes de contacto: qué startup pidió contacto a qué inversor, el mensaje opcional, el estado y las fechas.
- Correos: al publicar, la dirección del perfil recibe un correo de bienvenida con tu enlace privado; abrirlo confirma la dirección. Si pides recuperar tu enlace, cada perfil con esa dirección recibe uno nuevo que caduca en una hora. Solo las direcciones confirmadas reciben avisos de solicitudes de contacto (nuevas, aceptadas o rechazadas), cada uno con un enlace para darte de baja con un clic, y nunca más de 6 correos al día. El aviso de una solicitud aceptada lleva al fundador los datos de contacto que dio el inversor.
- Entrar con Google (opcional): Google nos da el email, el nombre y el ID de tu cuenta. El nombre y el email solo sirven para rellenarte el formulario. El ID, que nunca se muestra, solo vincula tus perfiles a esa cuenta para que puedas abrirlos entrando con ella, incluidos los perfiles con un email que Google avala, que entonces cuenta como confirmado.
- Insignia «Dominio verificado»: aparece si confirmaste un email del dominio de la web de la startup o entraste con una cuenta de Google Workspace de ese dominio, que además queda vinculada al perfil de esa startup.
- Código antiabuso: un hash con sal, irreversible, de tu dirección IP (en IPv6, de sus primeros 64 bits), nunca la IP en sí. Se guarda con los perfiles que tu conexión publica o denuncia, y en un registro de acciones (denuncias, emails mostrados) que sirve para aplicar límites diarios.

## Para qué y con qué base jurídica

- Perfiles, solicitudes de contacto, correos de bienvenida y entrada con Google: prestar el servicio que pides (art. 6.1.b RGPD).
- Avisos: tu consentimiento, que das al confirmar tu dirección y puedes retirar cuando quieras con el enlace de cada aviso (art. 6.1.a RGPD).
- Código antiabuso y registros: nuestro interés legítimo en frenar el spam, los perfiles falsos y la recogida masiva de emails, y en comprobar la entrega de los correos (art. 6.1.f RGPD).

## La base de datos de rondas

Recoge rondas de financiación de startups publicadas por la prensa y sus inversores: sobre todo firmas, pero también algunos business angels particulares. Para ellos, como exige el art. 14 RGPD:

- Datos: tu nombre y las rondas en las que la prensa te citó como inversor.
- Fuente: artículos públicos de EU-Startups, TechCrunch, Crunchbase News, AlleyWatch, LatamList, TechCabal, Inc42, BetaKit, Startup Daily, Wamda, Entrackr, El Referente, Maddyness y Startupticker, enlazados desde cada ronda.
- Tratamiento: un modelo de IA (Claude, de Anthropic, EE. UU.) lee esos artículos y extrae los datos de cada ronda. Con solo el nombre, el mismo modelo distingue además a los business angels (personas) de las firmas, para etiquetarlos en la vista Inversores. Solo guardamos esos datos, nunca el texto de los artículos.
- Finalidad y base jurídica: un registro gratuito y público de rondas de financiación, por nuestro interés legítimo, y el del público, en información ya publicada (art. 6.1.f RGPD).
- Destinatarios: cualquiera; la lista completa se puede descargar como rounds.json.
- Conservación: mientras MeetFund esté en línea, salvo que la entrada se corrija o se elimine.

Informar a cada persona por separado exigiría un esfuerzo desproporcionado (art. 14.5.b RGPD). Para corregir tus datos u oponerte a su uso, escribe a [{{email}}](mailto:{{email}}) indicando la ronda.

## Quién ve qué

- Cualquiera: la base de datos de rondas, los perfiles de startup salvo el email y la parte pública de los perfiles de inversor.
- El email del fundador: quien pulsa para verlo (un perfil cada vez, con un límite diario por conexión) y los inversores a los que la startup contacta.
- Los datos de contacto de un inversor: su titular y las startups cuyas solicitudes aceptó (en la web y en el aviso por correo).
- Una solicitud de contacto: la startup y el inversor implicados.
- Todo lo demás (claves, ID de la cuenta de Google, códigos y registros): solo MeetFund y sus proveedores.

## Proveedores y transferencias internacionales

- GitHub, Inc. (EE. UU.) aloja la web; para servir las páginas, trata las direcciones IP de los visitantes en sus registros de servidor (nuestro interés legítimo, art. 6.1.f RGPD). [Declaración de privacidad](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).
- Supabase, Inc. gestiona la base de datos y la API en servidores de la UE (Irlanda, AWS eu-west-1). [Política de privacidad](https://supabase.com/privacy).
- {{mailer}}
- Google LLC (EE. UU.) ofrece «Entrar con Google», según su propia [política de privacidad](https://policies.google.com/privacy).
- Anthropic, PBC (EE. UU.) gestiona Claude, el modelo de IA que lee los artículos de prensa de la base de datos de rondas; nunca recibe lo que escribes en los formularios. [Política de privacidad](https://www.anthropic.com/legal/privacy).

Las transferencias a GitHub y Google se amparan en el Marco de Privacidad de Datos UE-EE. UU. (Data Privacy Framework); las que van a los demás proveedores de fuera del Espacio Económico Europeo, en las cláusulas contractuales tipo de la Comisión Europea.

## Cuánto tiempo guardamos los datos

- Perfiles, con su logotipo y sus códigos: hasta que los borres o los retiremos.
- Solicitudes de contacto: se borran con el perfil de la startup o del inversor.
- Registro de correos (tipo, asunto, estado, fecha y un código irreversible de la dirección, nunca la dirección): 90 días como máximo.
- Registro de acciones: 2 días.
- Copias de seguridad técnicas: los datos borrados pueden permanecer en ellas un tiempo limitado.

## Tus derechos

Puedes pedir el acceso, la rectificación, la supresión, la limitación y la portabilidad de tus datos, oponerte al tratamiento basado en el interés legítimo y retirar tu consentimiento en cualquier momento, sin que afecte a lo anterior. Con tu enlace privado puedes editar o borrar tu perfil, y cada aviso tiene un enlace para darte de baja. Para todo lo demás, escribe a [{{email}}](mailto:{{email}}); respondemos en un mes y podemos pedirte que demuestres que los datos son tuyos. También puedes reclamar ante la Agencia Española de Protección de Datos (AEPD), [www.aepd.es](https://www.aepd.es), o ante la autoridad de tu país.

## Decisiones automatizadas

No tomamos ninguna con efectos jurídicos o igual de significativos. Conecta solo sugiere perfiles que pueden encajar; tú decides a quién contactar. Cualquier visitante puede denunciar un perfil, y con 5 denuncias se oculta automáticamente; si lo pides, una persona lo revisará.

## Cookies y almacenamiento local

MeetFund no usa cookies. Las fuentes y las imágenes salen del propio MeetFund, y las páginas públicas no envían nada a terceros; el script de Google solo se carga si pulsas «Entrar con Google». El almacenamiento local de tu navegador guarda:

- tu idioma;
- si elegiste «inversor» o «startup»;
- tus filtros en Conecta;
- las claves privadas de tus propios perfiles en ese dispositivo, para que sigas con la sesión iniciada.

Puedes borrarlo en la configuración del navegador; después necesitarás tu enlace privado para abrir tu perfil.

## Menores

MeetFund es para uso profesional y no está dirigido a menores de 18 años.

## Seguridad

Solo guardamos un hash de tu enlace privado, y todas las conexiones usan HTTPS. Tu enlace privado y los enlaces de nuestros correos funcionan como una contraseña: quien los tenga puede gestionar tu perfil. Si se filtran, «Cerrar sesión en todas partes» crea un enlace privado nuevo y desactiva el anterior en todas partes, también en tus correos.

## Cambios en esta política

Actualizaremos esta política cuando cambien MeetFund o la ley. La fecha de arriba indica la última versión, y anunciaremos en la web los cambios importantes.
