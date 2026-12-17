---
title: FNF Vocal Remover
description: Separa una mezcla en Voices.ogg e Inst.ogg para Friday Night Funkin'.
emoji: 🎤
colorFrom: purple
colorTo: blue
sdk: docker
app_port: 7860
---

Para crear un Docker Space, crea un Space nuevo con el SDK **Docker** y copia al repositorio del Space los archivos de este proyecto (`Dockerfile`, `app.py`, `fnf_vocalremover/` y `requirements.txt`).

El Space necesita hardware suficiente para ejecutar PyTorch y Demucs. Revisa el consumo y los límites de tu plan antes de procesar canciones largas.
