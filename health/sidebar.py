ALL = [{
'MENU' : "Saude",
'ICON' : "local_hospital",  # 🔥 identity médica

'SUBMENUS' : [
    {
        "icon": "space_dashboard",
        "menu": "Dashboard",
        "role": "view_health_dashboard",
        "route": "view_health_dashboard",
    },

    # 📊 CLÍNICA (dashboard dinâmico - saude/dashboard.py, motor
    # django_resaas.saas.core.dashboards. Entrada nova e adicional,
    # não substitui o "Dashboard" acima nem os 4 dashboards por grupo
    # já existentes mais abaixo - ver docs/architecture/dashboards.md)
    {
        "icon": "medical_services",
        "menu": "Clinic",
        "role": "view_dashboard_health_clinica",
        "route": "dashboard_health_clinica",
    },

    # ❤️ PORTAL DO PACIENTE (only profiles with view_patient_portal - the
    # Patient profile has no other saude permission, so this is its menu)
    {
        "icon": "favorite",
        "menu": "My Health",
        "role": "view_patient_portal",
        "route": "my_health",
    },

    # 👤 PACIENTE
    {
        "add_role": "add_paciente",
        "add_route": "add_paciente",
        "icon": "person",
        "menu": "Patient",
        "role": "list_paciente",
        "route": "list_paciente",
    },

    # 📅 CONSULTA
    {
        "add_role": "add_consulta",
        "add_route": "add_consulta",
        "icon": "health_and_safety",
        "menu": "Consultation",
        "role": "list_consulta",
        "route": "list_consulta",
    },

    # 🩺 MÉDICO
    {
        "add_role": "add_medico",
        "add_route": "add_medico",
        "icon": "medical_services",
        "menu": "Doctor",
        "role": "list_medico",
        "route": "list_medico",
    },

    # 🕒 HORÁRIO DO MÉDICO
    {
        "add_role": "add_horariomedico",
        "add_route": "add_horariomedico",
        "icon": "schedule",
        "menu": "Doctor Schedule",
        "role": "list_horariomedico",
        "route": "list_horariomedico",
    },

    # 💊 MEDICAÇÃO (grupo: gerador de menu suporta "submenu" aninhado,
    # ver "Dev" em django_resaas/engine/sidebar.py)
    {
        "menu": "Medication",
        "icon": "medication",
        "role": "list_receitamedica",
        "submenu": [
            {
                "icon": "space_dashboard",
                "menu": "Dashboard",
                "role": "view_dashboard_health_medicacao",
                "route": "view_dashboard_health_medicacao",
            },
            {
                "add_role": "add_receitamedica",
                "add_route": "add_receitamedica",
                "icon": "medication",
                "menu": "Prescription",
                "role": "list_receitamedica",
                "route": "list_receitamedica",
            },
            {
                "add_role": "add_medicamento",
                "add_route": "add_medicamento",
                "icon": "vaccines",
                "menu": "Medicine",
                "role": "list_medicamento",
                "route": "list_medicamento",
            },
        ],
    },

    # 📄 DOCUMENTOS MÉDICOS (grupo)
    {
        "menu": "Medical Documents",
        "icon": "assignment",
        "role": "list_atestadomedico",
        "submenu": [
            {
                "icon": "space_dashboard",
                "menu": "Dashboard",
                "role": "view_dashboard_health_documentos_medicos",
                "route": "view_dashboard_health_documentos_medicos",
            },
            {
                "add_role": "add_atestadomedico",
                "add_route": "add_atestadomedico",
                "icon": "assignment",
                "menu": "Medical Certificate",
                "role": "list_atestadomedico",
                "route": "list_atestadomedico",
            },
            {
                "add_role": "add_relatoriomedico",
                "add_route": "add_relatoriomedico",
                "icon": "description",
                "menu": "Medical Report",
                "role": "list_relatoriomedico",
                "route": "list_relatoriomedico",
            },
            {
                "add_role": "add_clinicalsummary",
                "add_route": "add_clinicalsummary",
                "icon": "summarize",
                "menu": "Clinical Summary",
                "role": "list_clinicalsummary",
                "route": "list_clinicalsummary",
            },
            {
                "add_role": "add_guiatransferencia",
                "add_route": "add_guiatransferencia",
                "icon": "transfer_within_a_station",
                "menu": "Transfer Referral",
                "role": "list_guiatransferencia",
                "route": "list_guiatransferencia",
            },
        ],
    },

    # 🧪 EXAMES (grupo)
    {
        "menu": "Exams",
        "icon": "biotech",
        "role": "list_pedidoexamemedico",
        "submenu": [
            {
                "icon": "space_dashboard",
                "menu": "Dashboard",
                "role": "view_dashboard_health_exames",
                "route": "view_dashboard_health_exames",
            },
            {
                "add_role": "add_pedidoexamemedico",
                "add_route": "add_pedidoexamemedico",
                "icon": "request_page",
                "menu": "Exam Request",
                "role": "list_pedidoexamemedico",
                "route": "list_pedidoexamemedico",
            },
            {
                "add_role": "add_examemedico",
                "add_route": "add_examemedico",
                "icon": "biotech",
                "menu": "Medical Exam",
                "role": "list_examemedico",
                "route": "list_examemedico",
            },
            {
                "icon": "tune",
                "menu": "Exam Parameters",
                "role": "list_examparameter",
                "route": "list_examparameter",
            },
            {
                "icon": "straighten",
                "menu": "Exam Reference Ranges",
                "role": "list_examreferencerange",
                "route": "list_examreferencerange",
            },
            {
                "add_role": "add_classeexamemedico",
                "add_route": "add_classeexamemedico",
                "icon": "category",
                "menu": "Exam Class",
                "role": "list_classeexamemedico",
                "route": "list_classeexamemedico",
            },
            {
                "add_role": "add_tipoexamemedico",
                "add_route": "add_tipoexamemedico",
                "icon": "tune",
                "menu": "Exam Type",
                "role": "list_tipoexamemedico",
                "route": "list_tipoexamemedico",
            },
        ],
    },

    # 🧬 HISTÓRICO CLÍNICO (grupo: factos correntes/longitudinais -
    # dados vitais, doenças e alergias correntes)
    {
        "menu": "Clinical History",
        "icon": "history_edu",
        "role": "list_dadovital",
        "submenu": [
            {
                "icon": "space_dashboard",
                "menu": "Dashboard",
                "role": "view_dashboard_health_historico_clinico",
                "route": "view_dashboard_health_historico_clinico",
            },
            {
                "add_role": "add_dadovital",
                "add_route": "add_dadovital",
                "icon": "monitor_heart",
                "menu": "Vital Sign",
                "role": "list_dadovital",
                "route": "list_dadovital",
            },
        ],
    },
    # which queue gives the tickets of each Reception Queue tab
    {
        "icon": "confirmation_number",
        "menu": "Reception queues",
        "role": "list_receptionqueue",
        "route": "list_receptionqueue",
    },
    # 💳 what clinical acts charge and consume (clinical_billing_service)
    {
        "icon": "request_quote",
        "menu": "Billing",
        "role": "list_clinicalcharge",
        "submenu": [
            {
                "icon": "rule",
                "menu": "Billing and materials",
                "role": "list_clinicalbillingrule",
                "route": "list_clinicalbillingrule",
            },
            {
                "icon": "receipt_long",
                "menu": "Charges",
                "role": "list_clinicalcharge",
                "route": "list_clinicalcharge",
            },
        ],
    },
]},

# 👥 PACIENTES - a direct top-level link to the patient list (one click),
# besides the "Patient" entry inside Saude above. ROUTE + ROLE: shown only
# with list_paciente (django_resaas UserAPIView.menus).
{
    'MENU': "Patients",
    'ICON': "groups",
    'ROUTE': "list_paciente",
    'ROLE': "list_paciente",
},
]
