# VivaBenx • Gestão de Áreas (Flask + MongoDB)

Sistema profissional para cadastro de áreas comuns, reservas, check-list (check-in/check-out),
registro de irregularidades com fotos e envio de e-mail para o cliente.

## Requisitos
- Python 3.10+
- MongoDB em execução
- (Opcional) SMTP para envio de e-mails

## Instalação

```bash
cd vivabenx-condo-app
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# edite o .env com seu MONGO_URI e SMTP
python index.py
```

Acesse: http://localhost:5010

## Funcionalidades
- Cadastro de áreas (com itens de check-list)
- Solicitação e listagem de reservas
- Check-in e Check-out com marcação Regular/Irregular por item, observações e upload de fotos
- Histórico completo de check-lists por reserva
- Envio de e-mail com informações da reserva (botão na tela de detalhes)

## Estrutura de dados (MongoDB)
- **areas**: `{ name, description, checklist_items[], created_at }`
- **reservations**: `{ area_id, user_name, user_email, start_dt, end_dt, status, created_at }`
- **inspections**: `{ reservation_id, area_id, type, items_status{item: regular|irregular}, items_notes{item: note}, general_notes, photos[], created_at }`

Uploads ficam na pasta `uploads/` (configurável via `.env`).
