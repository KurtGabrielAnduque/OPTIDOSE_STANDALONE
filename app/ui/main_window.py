from copy import deepcopy

from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QStackedWidget, QWidget

from app.mock_data.history_data import history_dashboard_data
from app.mock_services.mock_prediction_service import MockPredictionService
from app.mock_data.settings_payload import settings_payload
from app.ui.components.navigation_bar import NavigationBar
from app.ui.pages import (
    DashBoardPage,
    DosageRecommendationPage,
    HistoryPage,
    SettingsPage,
    TreatmentPage,
)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("OptiDose")
        self.resize(1024, 600)
        self.setMinimumSize(800, 500)

        main_container = QWidget()
        main_container.setObjectName("MainContainer")
        self.setCentralWidget(main_container)

        main_layout = QHBoxLayout(main_container)
        # Outer margin lets the white sidebar card float on the soft blue background
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(14)

        # Setup all pages
        self.dashboard = DashBoardPage()
        self.treatment = TreatmentPage(records = history_dashboard_data)
        self.history = HistoryPage()
        self.treatment.validation_session_saved.connect(self._refresh_treatment_records)
        self.settings = SettingsPage(active_settings=settings_payload)
        self.prediction_service = MockPredictionService(
            self.settings.settings_service.get_active_configuration, parent=self
        )
        self.dosage_recommendation = DosageRecommendationPage(
            prediction_service=self.prediction_service
        )

        # (Label, Icon filename in app/resources/images/, Page instance)
        nav_routes = [
            ("Dashboard", "dashboard.svg", self.dashboard),
            ("Dosage Prediction", "dosage.svg", self.dosage_recommendation),
            ("Treatment Assessment", "treatment.svg", self.treatment),
            ("History", "history.svg", self.history),
            ("Settings", "settings.svg", self.settings),
        ]

        nav_items = [(label, icon) for label, icon, _ in nav_routes]
        self.navigation_bar = NavigationBar(nav_items)

        self.pages = QStackedWidget()
        self.pages.setObjectName("PageStack")

        for _, _, page in nav_routes:
            self.pages.addWidget(page)

        self.navigation_bar.page_changed.connect(self.pages.setCurrentIndex)

        # Cross-page workflow connections
        # ----- CROSS PAGE FOR PROCEEDING TO DOSAGE PREDICTED ASSESSMENT
        self.dosage_recommendation.validate_dosage_requested.connect(self._handle_validate_dosage)
        # ----- CROSS PAGE THAT LEAD BACK THE OPERATOR TO THE DOSAGE PAGE IF it wants to perform treatment assessment
        # without doig the analysis first
        self.treatment.go_to_analysis_requested.connect(
            lambda: self._navigate_to(self.dosage_recommendation)
        )

        main_layout.addWidget(self.navigation_bar)
        main_layout.addWidget(self.pages)

    # cross site navigation
    # this is will be for navigating the user to the specific page that they must complete
    # before proceeding to their desire page
    def _navigate_to(self, target_page: QWidget) -> None:
        index = self.pages.indexOf(target_page)
        if index == -1:
            return

        self.pages.setCurrentIndex(index)

        # Keep the sidebar active state and SVG icon color in sync
        if hasattr(self.navigation_bar, "group_buttons"):
            btn = self.navigation_bar.group_buttons.button(index)
            if btn:
                btn.setChecked(True)
        if hasattr(self.navigation_bar, "_refresh_button_icons"):
            self.navigation_bar._refresh_button_icons()

    def _handle_validate_dosage(self, prediction_data: dict) -> None:
        # Recheck the explicit selection even if this slot is called directly.
        role = prediction_data.get("selected_for_validation")
        try:
            target = self.prediction_service.validation_target(prediction_data, role)
        except ValueError as exc:
            self.dosage_recommendation.show_notice(str(exc))
            return

        # The Treatment summary still reads its own copy of the selected recommendation.
        payload = deepcopy(prediction_data)
        payload["recommendation"] = target

        # access the current active settings get their current configuratino
        # save it as a settings used by the session
        settings = self.settings.settings_service.get_active_configuration()
        procedure = {key: deepcopy(settings[key]) for key in ("id", "name", "coagulation_config")}
        try:
            self.treatment.load_validation_data(payload, procedure=procedure)
        except ValueError as exc:
            self.dosage_recommendation.show_notice(str(exc))
            return
        self._navigate_to(self.treatment)

    def _refresh_treatment_records(self, _saved_record: dict) -> None:
        records = self.treatment.treatment_service.list_records()
        self.history.set_records(records)
        self.dashboard.set_data(records)
