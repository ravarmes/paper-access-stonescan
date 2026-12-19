<h1 align="center">
    <img alt="Fapes" src="assets/logo-fapes.png" width="300" />
    <img alt="Granimaster" src="assets/logo-granimaster.png" width="300" />
</h1>

<h3 align="center">
  StoneScan: Identificação Inteligente de Rochas Ornamentais
</h3>

<p align="center">Aplicativo de reconhecimento de rochas ornamentais utilizando inteligência artificial e visão computacional.</p>

<p align="center">
  <img alt="GitHub language count" src="https://img.shields.io/github/languages/count/ravarmes/StoneScan-ReactNative?color=%2304D361">

  <a href="http://www.linkedin.com/in/rafael-vargas-mesquita">
    <img alt="Made by Rafael Vargas Mesquita" src="https://img.shields.io/badge/made%20by-Rafael%20Vargas%20Mesquita-%2304D361">
  </a>

  <img alt="License" src="https://img.shields.io/badge/license-MIT-%2304D361">

  <a href="https://github.com/ravarmes/StoneScan-ReactNative/stargazers">
    <img alt="Stargazers" src="https://img.shields.io/github/stars/ravarmes/StoneScan-ReactNative?style=social">
  </a>
</p>

## :page_with_curl: Sobre o Projeto <a name="-about"/></a>

O StoneScan é um aplicativo móvel inovador que utiliza inteligência artificial para identificar rochas ornamentais através de fotografias tiradas por smartphones. Desenvolvido para atender tanto profissionais do setor quanto consumidores finais, o aplicativo emprega redes neurais avançadas para reconhecer e classificar diferentes tipos de rochas, como granitos e mármores, a partir de imagens de superfícies como pias, pisos e paredes.

O projeto é resultado de uma colaboração multidisciplinar entre estudantes de Sistemas de Informação e Técnico em Mineração, sob orientação docente. As informações sobre as rochas são baseadas em fontes autorizadas, incluindo o manual de rochas ornamentais do SindRochas e dados fornecidos por empresas parceiras do setor.

### :notebook_with_decorative_cover: Arquitetura do Sistema <a name="-architecture"/></a>

<img src="assets/architecture.png" width="700">

### Funcionalidades

- 📸 Identificação de rochas através de fotos
- 📚 Catálogo detalhado de rochas ornamentais
- ⭐ Sistema de avaliação pessoal
- 📱 Interface intuitiva e moderna
- 📋 Informações técnicas detalhadas
- 🔍 Histórico de identificações
- 📤 Compartilhamento de resultados

### Características das Rochas

Para cada rocha, o aplicativo fornece:
- Descrição detalhada
- Características físico-mecânicas
- Aplicações recomendadas
- Instruções de manutenção
- Sistema de avaliação pessoal

### Requisitos Técnicos

- Node.js 20 ou superior
- npm
- Expo SDK 54
- EAS CLI para gerar builds

### Como Executar

1. Clone o repositório e entre na pasta do app:
```bash
git clone https://github.com/ravarmes/StoneScan-ReactNative.git
cd StoneScan-ReactNative
```

2. Instale as dependências conforme o lockfile:
```bash
npm ci
```

3. Configure o Firebase. Copie `.env.example` para `.env` e preencha os valores do seu projeto:
```powershell
# Windows PowerShell
Copy-Item .env.example .env
```
```bash
# macOS/Linux
cp .env.example .env
```

Não versione `.env`; o arquivo já é ignorado pelo Git. Mantenha `.env.example` com valores de exemplo, sem credenciais reais.

4. Gere ou instale um development build para o dispositivo. O projeto usa módulos nativos e requer um development client:
```bash
npm install --global eas-cli
eas login
eas build --profile development --platform android
```

5. Inicie o Metro e abra o QR Code no dispositivo com o development build instalado:
```bash
npx expo start --dev-client
```

Os perfis `preview` e `production` também estão definidos em `eas.json`; use-os para gerar builds de distribuição.

### Estrutura do Projeto

```
StoneScan-ReactNative/
├── assets/             # Modelos, centroides OOD e imagens de marca
├── src/
│   ├── assets/images/  # Imagens do catálogo
│   ├── components/     # Componentes React
│   ├── navigation/     # Configuração de navegação
│   ├── screens/        # Telas do aplicativo
│   └── services/       # Serviços e contextos
├── App.js
├── app.config.js
├── app.json
├── eas.json
├── package.json
└── package-lock.json
```

### Tecnologias Utilizadas

- React Native
- Expo
- React Navigation
- AsyncStorage
- React Native Safe Area Context
- Expo Vector Icons
- TensorFlow Lite

## Desenvolvimento

O aplicativo está em desenvolvimento ativo. Novas funcionalidades e melhorias são adicionadas regularmente.

## Licença

Este projeto está sob a licença MIT. Veja o arquivo LICENSE para mais detalhes.
