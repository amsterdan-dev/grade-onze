# Materiais de demonstração

As duas confecções, equipes, estampas e valores são fictícios. A [demonstração](demonstracao/colecoes.webm) mostra a busca por ORLA-27 nas duas lojas e a escolha da Maré. A gravação de 13 segundos saiu do Chromium em 1280 × 944, sem áudio, autenticação ou dados de clientes. A [imagem estática](../web/e2e/visual.spec.ts-snapshots/colecoes-1440-linux.png) mostra como comparar preço e endereço sem reproduzir o vídeo.

## De onde vem cada material

| Material | Origem e arquivo de trabalho | Como usar no laboratório |
| --- | --- | --- |
| Símbolo e identidade | Desenho original do [11](../web/public/favicon.svg), [cores e tipografia](../DESIGN.md). O projeto instala as fontes pelo [Fontsource](../web/package.json) e os ícones de interface pelo Lucide. | O símbolo ocupa a aba. O nome por extenso e o endereço distinguem cada confecção. Preservar as licenças dos pacotes e os [créditos dos componentes](../THIRD_PARTY.md). |
| Coleção Orla | Imagens ilustrativas criadas com geração de imagem da OpenAI para o Grade Onze. [Detalhe da trama](../web/public/images/aurora-1122.webp), alternativas em [720](../web/public/images/aurora-720.webp) e [360](../web/public/images/aurora-360.webp) e [kit completo](../web/public/images/shop/kit.webp) de 1536 × 1024. | A imagem de apresentação e de compartilhamento traz duas vistas da mesma camisa, um calção e meiões. A camisa avulsa não inclui acessórios. A prévia social usa o endereço do laboratório. A revisão externa de compartilhamento depende do domínio autorizado. |
| Vitrine e personalização | Vetores originais [azul](../web/public/images/shop/blue.svg), [branco](../web/public/images/shop/white.svg), [verde](../web/public/images/shop/green.svg) e [molde](../web/src/features/seller-intake/ui/jersey.tsx). | Editar os SVGs no tamanho da prancheta. Conferir o [guia de medidas](../web/src/features/shop/ui/fields.tsx) e a prévia de nome e número. Uma variante pode ter medidas próprias. |
| Equipe | [Escudo](../web/public/images/campaigns/crest.svg), [linha](../web/public/images/campaigns/player.svg), [goleira](../web/public/images/campaigns/keeper.svg) e [prova](../web/src/features/artwork/ui/proof.tsx) do projeto. | Os modelos públicos servem à demonstração. A aprovação vale para uma revisão, grade e patrocinador determinados. Manter a arte privada de uma equipe fora das imagens públicas. |
| Comunicação e oficina | [Mensagens](../api/src/marketplace/modules/platform/infrastructure/mail.py), [recibo](../web/src/features/orders/ui/receipt.tsx), [bancada](../web/src/features/factory/ui/factory.tsx) e [expedição](../web/src/features/fulfillment/ui/dispatch.tsx) criados para as jornadas. | Abrir na caixa de teste, ler o estado por texto e comparar peça, ordem e remessa. A captura de tela não homologa um molde ou uma etiqueta física. |

## Revisar antes de trocar uma imagem

1. Identificar o titular da marca, da foto, do escudo e de cada patrocínio. Guardar privadamente a autorização, os canais permitidos e a vigência. As imagens de demonstração não permitem presumir autorização de um fabricante real.
2. Comparar frente, costas, cor, posição do escudo, fonte, número, tecido e medidas com a amostra aprovada pela confecção. Validar separadamente os arquivos industriais, a impressão em preto e branco e a leitura da etiqueta no tamanho final.
3. Atualizar a descrição acessível, a versão compacta e a prévia de compartilhamento. Repetir `./dev ui-check` e a [revisão de interface](interface.md). Conferir cada diferença visual antes de substituir uma referência.
4. No [piloto](piloto.md), registrar a confirmação do fornecedor e o teste no aparelho real. Reter a oferta em caso de divergência, expiração do direito ou identificação duvidosa da equipe.
