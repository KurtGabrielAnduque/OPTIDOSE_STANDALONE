from copy import deepcopy

from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QStackedWidget, QWidget

from app.mock_data.dosage_data import build_validation_payload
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
        self.treatment = TreatmentPage()
        self.history = HistoryPage()
        self.settings = SettingsPage(active_settings=settings_payload)
        self.dosage_recommendation = DosageRecommendationPage(
            get_settings=self.settings.settings_service.get_active_configuration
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
            payload = build_validation_payload(prediction_data, role)
        except ValueError as exc:
            self.dosage_recommendation.show_notice(str(exc))
            return

        # Only the existing Treatment page still expects a "recommendation".
        # Give it a separate display copy of the chosen aluminum sulfate dose.
        # Both original predictions and the selection remain in the same record.
        payload["recommendation"] = deepcopy(payload[role])
        payload["recommendation"]["predicted_treatment"] = "ALUMINUM SULFATE"
        self.treatment.load_validation_data(payload)
        self._navigate_to(self.treatment)
