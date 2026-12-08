from PySide6.QtWidgets import QMainWindow, QWidget, QHBoxLayout, QStackedWidget
from app.ui.pages import (
    DashBoardPage,
    DosageRecommendationPage,
    HistoryPage,
    SettingsPage,
    TreatmentPage,
)
from app.ui.components.navigation_bar import NavigationBar
from app.mock_data.settings_payload import settings_payload
from app.mock_data.treatment_data import initial_validation_data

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
        self.dosage_recommendation = DosageRecommendationPage()
        self.treatment = TreatmentPage()
        self.history = HistoryPage()
        self.settings = SettingsPage(active_settings=settings_payload)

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
        self.treatment.go_to_analysis_requested.connect(lambda: self._navigate_to(self.dosage_recommendation))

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

    # function that will lead the user to the treatment assessment page
    # after the raw water anaylsis process
    def _handle_validate_dosage(self, prediction_data: dict) -> None:
        # Merge the completed prediction payload with the initial validation structure
        payload = initial_validation_data
            # I think instead of passing the prediction data
            # its better if I pass the processed intial validation data
            # because it also contains a similar data as the prediciton data
        print(payload)
        self.treatment.load_validation_data(payload)
        self._navigate_to(self.treatment)