# Política de privacidade

_Última atualização: {{updated}}_

Esta política explica como a MeetFund ({{site}}) utiliza dados pessoais. A MeetFund não tem cookies, estatísticas, publicidade nem rastreadores. Navegar não exige dados; para publicar um perfil, tem de preencher os campos obrigatórios.

## Quem é o responsável

O responsável pelo tratamento é {{owner}} (NIF/CIF {{id}}), {{address}}. Para qualquer pedido sobre os seus dados, escreva para [{{email}}](mailto:{{email}}). Aplicamos o RGPD e a legislação espanhola (LOPDGDD e LSSI-CE).

## Que dados utilizamos

- Perfil de startup: nome da startup, site, apresentação numa frase, descrição, setor, país, cidade, ano de fundação, dimensão da equipa, fase, montante procurado e angariado, tração, nome, cargo e email do fundador, ligações para o deck, o calendário e o LinkedIn, e idioma da página, além do ícone do seu site, que o nosso servidor guarda como logótipo.
- Perfil de investidor: nome, empresa ou fundo, tipo, setores, fases, regiões, ticket mínimo e máximo, tese, país e site, mais dados de contacto privados (email, ligação para o calendário ou LinkedIn; pelo menos um). Se reivindicar um investidor da base de dados de rondas, também qual; só aparece como seu depois de confirmar um email do domínio do respetivo site.
- Pedidos de contacto: que startup contactou que investidor, a mensagem opcional, o estado e as datas.
- Emails: ao publicar, o endereço do perfil recebe um email de boas-vindas com a sua ligação privada; abri-la confirma o endereço. Se pedir para recuperar a sua ligação, cada perfil com esse endereço recebe uma nova, que expira ao fim de uma hora. Só os endereços confirmados recebem avisos de pedidos de contacto (novos, aceites ou recusados), cada um com uma ligação para os desativar com um clique, e nunca mais de 6 emails por dia. O aviso de um pedido aceite leva ao fundador os dados de contacto que o investidor indicou.
- Iniciar sessão com o Google (opcional): a Google dá-nos o email, o nome e o ID da sua conta. O nome e o email só preenchem o formulário por si. O ID, nunca mostrado, só associa os seus perfis a essa conta, para que os abra iniciando sessão, incluindo perfis com um email garantido pela Google, que fica então confirmado.
- Selo «Domínio verificado»: aparece se confirmou um email do domínio do site da startup ou iniciou sessão com uma conta Google Workspace desse domínio, que fica também associada ao perfil da startup.
- Código antiabuso: um hash com sal, irreversível, do seu endereço IP (em IPv6, dos seus primeiros 64 bits), nunca o próprio IP. É guardado com os perfis que a sua ligação à internet publica ou denuncia, e num registo de ações (denúncias, emails mostrados) usado para os limites diários.

## Finalidades e fundamento jurídico

- Perfis, pedidos de contacto, emails de boas-vindas e início de sessão com o Google: prestar o serviço que pede (art. 6.1.b RGPD).
- Avisos: o seu consentimento, dado ao confirmar o endereço e que pode retirar a qualquer momento com a ligação de cada aviso (art. 6.1.a RGPD).
- Código antiabuso e registos: o nosso interesse legítimo em travar spam, perfis falsos e a recolha massiva de emails, e em verificar a entrega (art. 6.1.f RGPD).

## A base de dados de rondas

Reúne rondas de financiamento de startups noticiadas pela imprensa e os respetivos investidores: sobretudo empresas, mas também alguns business angels individuais. Para estes, como exige o art. 14 RGPD:

- Dados: o seu nome e as rondas em que a imprensa o citou como investidor.
- Fonte: artigos públicos da EU-Startups, TechCrunch, Crunchbase News, AlleyWatch, LatamList, TechCabal, Inc42, BetaKit, Startup Daily, Wamda, Entrackr, El Referente, Maddyness e Startupticker, com ligação a partir de cada ronda.
- Tratamento: um modelo de IA (Claude, da Anthropic, EUA) lê esses artigos e extrai os dados de cada ronda. Apenas a partir do nome, o mesmo modelo distingue ainda os business angels (pessoas) das firmas, para os assinalar na vista Investidores. Guardamos apenas esses dados, nunca o texto dos artigos.
- Finalidade e fundamento jurídico: um registo gratuito e público de rondas de financiamento, com base no nosso interesse legítimo, e no do público, em informação já publicada (art. 6.1.f RGPD).
- Destinatários: qualquer pessoa; a lista completa pode ser descarregada como rounds.json.
- Conservação: enquanto a MeetFund estiver online, salvo se a entrada for corrigida ou eliminada.

Informar cada pessoa individualmente exigiria um esforço desproporcionado (art. 14.5.b RGPD). Para corrigir os seus dados ou opor-se à sua utilização, escreva para [{{email}}](mailto:{{email}}) indicando a ronda.

## Quem vê o quê

- Qualquer pessoa: a base de dados de rondas, os perfis de startup exceto o email e a parte pública dos perfis de investidor.
- O email do fundador: quem clica para o ver (um perfil de cada vez, com um limite diário por ligação à internet) e os investidores que a startup contacta.
- Os dados de contacto de um investidor: o titular do perfil e as startups cujo pedido aceitou (no site e no aviso por email).
- Um pedido de contacto: a startup e o investidor envolvidos.
- Tudo o resto (chaves, ID da conta Google, códigos e registos): apenas a MeetFund e os seus prestadores.

## Prestadores e transferências internacionais

- A GitHub, Inc. (EUA) aloja o site; para servir as páginas, trata os endereços IP dos visitantes nos seus registos de servidor (o nosso interesse legítimo, art. 6.1.f RGPD). [Declaração de privacidade](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).
- A Supabase, Inc. gere a base de dados e a API em servidores na UE (Irlanda, AWS eu-west-1). [Política de privacidade](https://supabase.com/privacy).
- {{mailer}}
- A Google LLC (EUA) disponibiliza «Iniciar sessão com o Google», segundo a sua própria [política de privacidade](https://policies.google.com/privacy).
- A Anthropic, PBC (EUA) gere o Claude, o modelo de IA que lê os artigos de imprensa da base de dados de rondas; nunca recebe o que escreve nos formulários. [Política de privacidade](https://www.anthropic.com/legal/privacy).

As transferências para a GitHub e a Google baseiam-se no Quadro de Privacidade de Dados UE-EUA (Data Privacy Framework); as que vão para os outros fornecedores fora do Espaço Económico Europeu, nas cláusulas contratuais-tipo da Comissão Europeia.

## Durante quanto tempo guardamos os dados

- Perfis, com o logótipo e os códigos: até que os apague ou nós os retiremos.
- Pedidos de contacto: apagados com o perfil da startup ou do investidor.
- Registo de emails (tipo, assunto, estado, data e um código irreversível do endereço, nunca o endereço): 90 dias no máximo.
- Registo de ações: 2 dias.
- Cópias de segurança técnicas: os dados apagados podem ficar nelas por tempo limitado.

## Os seus direitos

Pode pedir acesso, retificação, apagamento, limitação e portabilidade dos seus dados, opor-se ao tratamento baseado no interesse legítimo e retirar o seu consentimento a qualquer momento, sem afetar o tratamento anterior. Com a sua ligação privada, pode editar ou apagar o seu perfil, e cada aviso tem uma ligação para os desativar. Para tudo o resto, escreva para [{{email}}](mailto:{{email}}); respondemos no prazo de um mês e podemos pedir-lhe que demonstre que os dados são seus. Pode também apresentar reclamação à Agência Espanhola de Proteção de Dados (AEPD), [www.aepd.es](https://www.aepd.es), ou à autoridade do seu país.

## Decisões automatizadas

Não tomamos nenhuma com efeitos jurídicos ou igualmente significativos. A secção «Conectar» apenas sugere perfis que podem ser adequados; a decisão de quem contactar é sua. Qualquer visitante pode denunciar um perfil, e 5 denúncias ocultam-no automaticamente; a pedido, será revisto por uma pessoa.

## Cookies e armazenamento local

A MeetFund não utiliza cookies. Os tipos de letra e as imagens vêm da própria MeetFund, e as páginas públicas não enviam nada a terceiros; o script da Google só é carregado se clicar em «Iniciar sessão com o Google». O armazenamento local do seu navegador guarda:

- o seu idioma;
- se escolheu «investidor» ou «startup»;
- os seus filtros na secção «Conectar»;
- as chaves privadas dos seus próprios perfis nesse dispositivo, para manter a sessão iniciada.

Pode apagá-lo nas definições do navegador; depois, precisará da sua ligação privada para abrir o seu perfil.

## Menores

A MeetFund destina-se a uso profissional e não se dirige a menores de 18 anos.

## Segurança

Guardamos apenas um hash da sua ligação privada, e todas as comunicações usam HTTPS. A sua ligação privada e as ligações dos nossos emails funcionam como uma palavra-passe: quem as tiver pode gerir o seu perfil. Se forem divulgadas, «Terminar sessão em todo o lado» cria uma nova ligação privada e desativa a anterior em todo o lado, emails incluídos.

## Alterações a esta política

Atualizaremos esta política quando a MeetFund ou a lei mudarem. A data no topo indica a versão mais recente, e anunciaremos no site as alterações importantes.
