## Context

# Plano de correção dos 588 bloqueios HDRP → URP

O [plano de remediação](../specs/hdrp-urp-visual-remediation/plan.md) já cobre as 21 cenas. O relatório `generated/urp-audit-report-2026-12-14-color-copy-fix-current-player.json` confirma URP sem assemblies HDRP, mas o menu ainda tem vegetação ciana e regiões estouradas, a captura do Pet Shop tem o menu sobreposto e Gold 1 fica quase branco após a cutscene. Carregar as cenas não comprova equivalência visual.

**Objetivo:** resolver os 588 IDs originais com evidência verificável e sem novos bloqueios. Há **392 detecções atuais** (133 Volumes remapeados mas não validados, 238 materiais únicos, 12 referências a shaders provisórios e 9 candidatos a passes) e **196 registros sem detecção atual** (191 materiais e 5 referências a shaders). Estes últimos já estão nas prioridades por cena; não somá-los de novo. As sete ambiguidades de câmera são externas à fila.

**Escopo:** seguir a [especificação](../specs/hdrp-urp-visual-remediation/spec.md), as [prioridades](../specs/hdrp-urp-visual-remediation/blocker-prioritization.md) e a [regra de repetibilidade](../specs/hdrp-urp-visual-remediation/idempotence.md). Unity 2020.3.9f1, URP 10.5, C# 8, Linux/Vulkan. Trabalhar nos geradores versionados, nunca corrigir manualmente `generated/` nem alterar `original/`, saves ou a referência selada. Android, Switch e homologação GLES3 ficam fora desta rodada.

## Execução por lotes

Em cada lote, adicionar primeiro o teste que reproduz a falha, confirmar que falha pelo motivo esperado, aplicar a correção mínima e repetir o teste. Para cada recurso compartilhado, rever todas as cenas consumidoras antes de encerrar seus IDs.

### 1. Tornar possível provar uma correção sem afrouxar a auditoria

- [ ] Validar `generated/hdrp-reference-v2.json` com `scripts/urp_reference.py:load`, a disponibilidade do projeto, player, log correspondente, Docker, licença e Vulkan/X11. Repetir a auditoria com caminhos explícitos e guardar o relatório inicial datado. Comparar IDs e categorias com `baseline.json`; reportar divergências sem redefinir a base.
- [ ] Em `tests/test_urp_audit_evidence.py:113`, substituir a exigência de que todos permaneçam bloqueados pela invariável de **588 IDs únicos e imutáveis**, particionados em abertos e resolvidos. Testar fila parcial e vazia em `tests/test_urp_priority_export.py`, ID desconhecido, evidência ausente/incompatível, nova falha fora da base e reabertura de um `fixed` que regrediu.
- [ ] Em `scripts/audit_urp_migration.py`, separar inventário de falhas. `scan_volume_profiles()` hoje reconverte o GUID de destino para o de origem e acusa todo remapeamento; `pass_evidence()` sempre devolve quatro requisitos pendentes e `main()` soma a lista inteira. Preservar todos os registros brutos e seus consumidores. Alimentar `baseline_evidence()` e `total_blockers` com **os mesmos subconjuntos não verificados**, derivados dos testes técnicos de 3 e 5, nunca do status declarado. Sem nova prova o resultado deve continuar em 588 no mesmo estado de entrada.
- [ ] Validar a evidência por ID em `scripts/urp_evidence.py`: motivo, origem, regra, cenas, revisão e hashes do artefato testado. `fixed` exige ausência da falha e prova no player; `not_applicable` exige demonstração reproduzível de ausência de uso em runtime. Arquivo genérico em `docs/`, GUID válido, `pending_review` ou falta de referência serializada não bastam. Evidência incompatível com o recurso atual reabre o item.

### 2. Obter capturas confiáveis antes de calibrar

- [ ] Em `tests/test_urp_repeatability.py`, reproduzir dois componentes habilitados no mesmo objeto com máscaras diferentes. Em `scripts/migrate_hdrp_to_urp.py:migrate_cameras` e `scripts/urp_conversion.py:convert_cameras`, cruzar cena, dono, fileID e vínculo real do componente com a câmera. Resolver os dois casos de Gold 1, um de Gold 3 e quatro de GameIntro com a referência limpa e evidência de uso. Se faltar vínculo na v2, complementar `scripts/urp_reference.py:scene_data` em nova referência independente. Não escolher pela ordem ou pelo valor da máscara; preservar as 19 máscaras principais.
- [ ] Estender `LinuxSmokeTestRunner.CaptureScene` gerado por `scripts/prepare_unity_project.py`, `scripts/build_unity_linux.py` e `scripts/test_linux_ui_flow.py`. Capturar após confirmar cena, câmera ativa, estado da interface e frame estável. Registrar máscara, pilha de Volumes, luzes, renderizadores e materiais visíveis. Usar `scripts/urp_evidence.py:manifest` com identificação do build e imagens Unity 1280×720. Testar câmera remanescente do menu, quadro obsoleto e resolução errada em `tests/test_build_unity_linux.py` e `tests/test_urp_linux_ui_flow.py`.
- [ ] Obter pares comparáveis no menu, Pet Shop pela câmera da cutscene sem UI residual e Gold 1 via Saves → MapScene → nível 1 → Skip. Comparar no mesmo player os modos normal, `copy`, `depth`, `background-pre` e `-iamfish-disable-environment-pass`. Este último mantém `LightingPass` ativo: isolar também iluminação, pós-processamento e materiais em Gold 1 antes de atribuir o branco à névoa.

### 3. Corrigir os 133 Volumes por perfil e efeito

- [ ] Ampliar `scripts/inventory_urp_environment.py:inventory` dos cinco tipos atuais para os nove, relacionando parâmetros originais, valores migrados e perfis consumidores. Começar pelos 13 IDs de menu/Puffer, depois 10 compartilhados e 110 restantes. Reutilizar `scripts/urp_environment.py:install` e `restore_parameters`; preservar ativação, pesos, prioridade, máscaras, transições e campos não gerenciados.
- [ ] Em `scripts/urp_fog/IamFishHeightFogFeature.cs`, `IamFishHeightFog.shader` e `scripts/urp_shaders/`, verificar o efeito real de céu, névoa, luz indireta, sombras, reflexão e refração. Corrigir parâmetros ignorados e implementar os efeitos necessários no consumidor URP. Manter exposição neutra sem calibração por cena; não usar multiplicador global. Exigir correspondência dos campos, consumidor ativo e efeito observado. Testar override desligado, mistura local/global, parâmetros sem consumidor e cópia de cor em `tests/test_urp_environment_inventory.py` e `tests/test_urp_height_fog.py`.

### 4. Corrigir materiais e validar os registros que desapareceram

- [ ] Partir de `priority-material-binding-map.csv` e `scripts/urp_reachability.py:serialized_scene_reachability`. Completar os 24 usos indiretos entre os 58 materiais prioritários e 165 compartilhados; continuar pelos demais até cobrir os 429 IDs de material. Deduplicar por caminho os 129 sem vínculo e 223 consumidores, com 114 em comum. Revisar os 191 sem detecção junto às mesmas famílias.
- [ ] Criar `tests/test_urp_texture_bindings.py` e compartilhar a validação entre `_unbound_texture_materials`, `_custom_shader_texture_bindings` e `scan_texture_consumers`. Começar pelos três SDF CoopBlack/Futura em `Material/`: usar `_is_tmp_font_material` e validar atlas, amostragem de `_MainTex` e glifos, sem dispensar toda a pasta. Testar também propriedade só declarada, variante inativa e duas entradas com a mesma textura mas semânticas diferentes.
- [ ] Corrigir `restore_properties`/`migrate_material` em `scripts/migrate_hdrp_to_urp.py`, `shader_for`/`install_shaders` em `scripts/urp_conversion.py` e as famílias em `scripts/urp_shaders/`. Validar canais, UV, normais, tintura, alfa e palavras-chave em PBR, camadas, vegetação, olhos, água e VFX. Não copiar textura desconhecida para `_BaseMap`. Verificar a animação de `_disolveValue` nos dois materiais de Gold 1, não só a ausência do aviso.

### 5. Verificar 17 referências a shaders e nove candidatos a passes

- [ ] Rastrear os 12 materiais em `Resources` e as cinco transições sem detecção por prefab, carregamento via código, Addressables, inclusão no build e uso observado. Verificar `scripts/urp_conversion.py:transitions`. Substituir shaders provisórios usados; comprovar separadamente qualquer caso exclusivo do Editor. Testar carregamento indireto em `tests/test_urp_reachability.py`.
- [ ] Distinguir passes de serviços auxiliares. Implementar o que faltar em `scripts/urp_passes/` e registrar via `IamFishUrpSetup` gerado por `scripts/prepare_unity_project.py`. Verificar profundidade/interseção da água, ordem pré/pós-transparência, sombras translúcidas e produtores de mapas/forças/água de veículos. Em `tests/test_urp_pass_evidence.py`, exigir por candidato ativação, recursos produzidos e lidos, ordem e consumidor. Um passe de névoa registrado, recurso ausente ou ordem invertida não aprova nenhum outro candidato.

## Verificação e encerramento

- [ ] Por lote, executar `python3 -m unittest discover -s tests -p 'test_urp_*.py'`, reutilizar o player para diagnósticos e recompilar no destino gerenciado apenas quando os insumos mudarem. Testar as cenas afetadas. Armazenar capturas locais em `.playwright-mcp/` por execução, ajustando o destino dos wrappers; registrar hashes, comparação, dados técnicos e resultado por ID em `docs/specs/hdrp-urp-visual-remediation/visual-evidence.md` e `scene-matrix.md`. Atualizar apenas `resolutions` em `baseline.json` com justificativas comprovadas. Sem evidência, manter aberto.
- [ ] Para a rodada final, usar `UNITY_LICENSE_FILE` apontando ao arquivo local, `PLAYER_DIR` apontando para `generated/builds/linux` e `AUDIT_REPORT` como caminho datado em `generated/`. Executar em ordem, preservando relatórios e logs por rodada:

```bash
python3 tools/check_all.py
python3 -m unittest discover -s tests
python3 scripts/check_urp_repeatability.py --license-file "$UNITY_LICENSE_FILE"
python3 scripts/migrate_hdrp_to_urp.py --check
python3 scripts/build_unity_linux.py --development --scenes all
python3 scripts/test_linux_ui_flow.py --binary "$PLAYER_DIR/IAmFish.x86_64" --input-mode keyboard --graphics-api vulkan
python3 scripts/audit_urp_migration.py --strict --player-dir "$PLAYER_DIR" --player-log generated/logs/linux_player_smoke.log --report "$AUDIT_REPORT"
python3 scripts/export_urp_priority_queue.py --report "$AUDIT_REPORT"
```

- [ ] Confirmar Gates A/B nas duas passagens de `check_urp_repeatability.py`, zero diferenças de SHA-256 e mtime em `Assets`, `Packages` e `ProjectSettings`. Inspecionar `changed` **e** `pending` vazios no relatório de migração: hoje o código de saída não reprova pendências sozinho. Exigir build sem erros, URP sem HDRP, 21/21 cenas, fluxo de teclado até gameplay e zero crashes ou exceções. Comparar antes/depois com o original local via Wine isolado ou referências fornecidas; aprovar visualmente as 21 cenas, incluindo menu e Pet Shop sem branco indevido, vegetação ciana ou fragmentação, e Gold 1 legível após a cutscene.
- [ ] Só declarar conclusão com 588 IDs contabilizados, zero abertos, `baseline_resolution_issues=[]`, `prioritized_queue=[]`, `total_blockers=0` e `--strict` retornando 0. Atualizar a especificação e o plano existentes, prioridades, índices `docs/README.md` e `docs/specs/README.md`, `docs/sot/{architecture,hdrp-to-urp-mapping,quality-gates}.md` e `CLAUDE.md` conforme resultados. Conferir links locais e `git diff --check`. Se faltar referência, licença, captura confiável ou validação de um efeito, registrar os IDs e a causa sem declarar o gate aprovado.

## Registro de execução — 2026-12-15

- A auditoria inicial datada preserva os 588 IDs da base e os deixa abertos; nenhuma resolução foi adicionada sem evidência. A fila continua contabilizando registros ausentes de detecção como pendentes de prova.
- A referência independente foi atualizada para v3 com vínculos câmera/componente. A checagem ainda mantém sete donos ambíguos: cada um tem dois componentes HDRP habilitados ligados à mesma câmera. Nenhuma máscara foi escolhida por ordem ou valor.
- O inventário e as comparações de Volume cobrem os nove tipos HDRP encontrados. As validações de bindings compartilham análise de ShaderLab e cobrem amostragem real, variantes ativas, aliases e UVs.
- `tools/check_all.py` passou com 93 testes; `unittest discover` passou com 120 testes e um skip; `compileall` e `git diff --check` passaram.
- O Development Build de 15/12 compilou com zero erros C# e zero erros de BuildSummary. O smoke confirmou Vulkan na RX 570 e navegação das seis opções gráficas. A passagem de todas as cenas terminou durante o carregamento de `Cut_scene_reunion`, sem relatório final.
- O manifesto das capturas do smoke rejeitou quadros de inicialização cuja câmera ainda era `MainMenuEnvironment`; somente `MainMenuEnvironment` e `MapScene` passaram os critérios de cena, câmera e estabilidade. A captura do menu continua visualmente reprovada: folhagem ciana, áreas brancas e console de desenvolvimento visível.
- O runner de UI com `-iamfish-ui-test` foi incluído no Development Build; duas execuções confirmaram a prioridade alta. Uma captura Unity mostrou Saves e um slot existente, mas OCR coberto pela Development Console encerrou o fluxo; a repetição seguinte expirou antes da primeira cena. O wrapper agora aceita quadro interno fresco com traces de `SavesMenu`/slot e separa navegação de qualidade de captura; testes focados passaram, mas o fluxo completo ainda não foi validado após essa alteração.
- A repetibilidade licenciada passou Gates A/B duas vezes: 18 assemblies no Roslyn, Gate B sem erros C#, zero diferenças de SHA-256/mtime em 46.900 arquivos de `Assets`, `Packages` e `ProjectSettings`. Relatório: `generated/urp-full-repeat.json`.
- O Development Build atualizado compilou com zero erros C# e zero erros de BuildSummary. O smoke Vulkan direcionado passou 3/3 cenas prioritárias, opções gráficas (6 dropdowns), TMP e shims, sem exceções. O probe agora fecha painéis persistentes antes das capturas de Puffer/Gold; os quadros deixam de conter o menu, mas Puffer permanece quase branco e Gold continua superexposto e com enquadramento de carregamento direto. Nenhuma captura recebeu aprovação visual.
- A auditoria estrita final manteve os 588 IDs abertos (133 Volume, 429 material, 17 shader, 9 pass), `baseline_resolution_issues=[]`; a fila exportada tem 588 linhas. O comando estrito retornou 1 conforme os bloqueios permanecem. A referência ainda tem sete identidades de câmera ambíguas. Relatório: `generated/urp-audit-report-fix-urp-588-final-2026-12-15.json`.
- O plano continua incompleto: faltam semântica verificada para os bindings, correções e comparação visual das 21 cenas, rota UI completa até gameplay e resolução comprovada dos IDs. Os registros sem evidência continuam abertos; não redefinir a base nem declarar o gate final aprovado.

## Registro de execução — 2026-12-16

- A primeira correção material foi aplicada de modo específico ao shader `IamFish_VFX_vfx_premultiplied_bubble`: `Base Color` → `_BaseMap`, `Normal` → `_BumpMap`, com `_NORMALMAP` e `_ALPHAPREMULTIPLY_ON`. O migrador atualizou três materiais consumidores: `vfx_sewer_bubble`, `vfx_fish_bubble` e `vfx_cutscene_bubble`.
- O teste reproduz a falha antes da regra, verifica que o alias só é aceito com a referência independente do shader, confirma a conversão e a segunda execução sem alterações. `python3 -m unittest tests.test_urp_texture_bindings` passou 11 testes. A migração real reportou três arquivos alterados; `--check` subsequente reportou `changes=0` e manteve sete identidades de câmera pendentes.
- O Development Build de 16/12 compilou com zero erros C# e zero erros BuildSummary. Smoke Vulkan do menu e Puffer 1 passou 2/2 no AMD Radeon RX 570, sem crashes, NRE ou DLL ausente. A captura do menu continua com folhagem ciana e áreas claras; Puffer 1 continua quase branco. O lote não tem aprovação visual e não fecha IDs.
- O fluxo por teclado completou Saves → slot existente → MapScene → Gold 1 → Skip, sem fallback para mouse, crash, NRE ou DLL ausente. A captura interna confirma Saves e `Save exists True`; a captura de Gold 1 após Skip ainda está quase branca e com avisos de referência de posição. A rota UI passa; a qualidade visual continua reprovada.
- As cinco capturas e hashes foram registradas em `visual-evidence.md`. A auditoria estrita de 16/12 terminou com 588 IDs abertos, `baseline_resolution_issues=[]` e fila exportada com 588 linhas. Os bindings reduziram as detecções atuais de textura sem binding de 114 para 111; os três IDs de bolhas seguem abertos como `requires player evidence`, pois o jogador continua visualmente defeituoso. Relatório: `generated/urp-audit-report-fix-urp-588-bubble-2026-12-16.json`.
- O plano geral permanece incompleto: os defeitos de Volume/atmosfera, vegetação, água e iluminação continuam visíveis; a maior parte dos 588 IDs ainda exige correção e prova, e 19 cenas ainda não têm comparação visual aprovada.

### Lote de bindings por grafo de origem — 2026-12-16

- O grafo `BreadCollectible_Shader Graph` confirmou `Diffuse` e `Normal`; a migração agora liga esses campos a `_BaseMap` e `_BumpMap` sem compartilhar referências entre as duas texturas.
- O grafo `IamFish_VFX_vfx_premultiplied_particle` confirmou `Base Color`/`Normal`, e os materiais confirmaram `BlendMode=4`, `SrcBlend=One`, `DstBlend=OneMinusSrcAlpha`. O migrador aplicou os bindings, `_NORMALMAP` e `_ALPHAPREMULTIPLY_ON` em oito materiais. `UV Distortion Map` e sparkle permanecem sem consumidor URP comprovado.
- As duas texturas normais inspecionadas têm `textureType: 1`; os testes reproduziram as falhas antes da correção e agora verificam aliases, importação, keywords, slots ainda sem consumidor e segunda migração idempotente. A suíte `test_urp_*.py` passou 100 testes; `migrate_hdrp_to_urp.py --check` reportou `changes=0` e sete ambiguidades de câmera.
- Os scans focados pós-migração reportam 102 materiais sem binding padrão e 160 materiais com consumidores de textura ainda não confirmados. Esses números não são uma nova auditoria estrita: o jogador ainda precisa ser reconstruído. Nenhum ID foi fechado e o último ledger estrito permanece em 588 abertos.
- Próximo passo deste lote: Development Build novo, smoke/capturas das cenas consumidoras dos materiais e strict audit com o fingerprint do novo player. A aprovação visual continua pendente.

### Captura de menu e diagnóstico do Volume — 2026-12-16

- O runner Linux agora localiza a janela X11 do processo Unity e reasserta foco durante o smoke. Dois testes cobrem janela visível tardia e ausência de `xdotool`; os 29 testes de `test_build_unity_linux.py` passaram (um teste live ficou skipped por padrão).
- Smoke Vulkan direcionado do menu passou 1/1 no AMD Radeon RX 570, com seis dropdowns navegáveis e zero exceptions/NRE/DLL ausente. `generated/linux-smoke-menu-tree-focus-2026-12-16.json`; captura estável no manifesto sob `.playwright-mcp/smoke/1797439810091597809/`.
- A captura do menu após o lote do grafo Tree ainda tem folhagem ciana, regiões brancas e Development Console. Nenhum ID de material recebeu aprovação visual.
- No Puffer 1, desabilitar só a névoa analítica não remove a lavagem; desabilitar todo o passe de ambiente deixa o peixe colorido, mas a câmera é uma carga direta sem rota de gameplay. O diagnóstico de depth confirma geometria no buffer. A causa exata do whiteout e os efeitos por perfil continuam abertos.
- Nenhum dos 588 IDs foi encerrado. A auditoria estrita contra o novo player não terminou: após mais de nove minutos bloqueada em I/O, foi interrompida sem gerar relatório. A última auditoria concluída permanece em 588 IDs abertos.
- Esta rodada priorizou instrumentação, capturas e diagnóstico em vez de implementar e validar lotes suficientes para resolver os IDs. O objetivo dos 588 bloqueios não foi concluído; todos permanecem abertos na base. A correção do runner é infraestrutura de validação, não uma resolução de bloqueio.
