from copy import deepcopy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QMessageBox, QStackedWidget, QWidget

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
        records = history_dashboard_data
        self.dashboard = DashBoardPage(data=records)
        self.treatment = TreatmentPage(records=records)
        self.history = HistoryPage(records=records)
        self.treatment.validation_session_saved.connect(self._refresh_treatment_records)
        self.settings = SettingsPage(active_settings=settings_payload)
        self.prediction_service = MockPredictionService(
            self.settings.settings_service.get_active_configuration,
            parent=self,
            existing_records=records,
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

    def _choose_treatment_session(self, current_ref: str, next_ref: str, trials: int) -> str:
        box = QMessageBox(self)
        box.setWindowTitle("Unfinished Treatment session")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(f"Resume treatment for {current_ref}?")
        incoming = (
            f"a new analysis for {next_ref}" if current_ref == next_ref else next_ref
        )
        progress = (
            "No trials have been completed yet." if trials == 0
            else f"This session has {trials} unsaved trial{'s' if trials != 1 else ''}."
        )
        box.setInformativeText(
            f"{progress}\n\n"
            f"Discard and load will erase this session and open {incoming} "
            "without saving to History.\n\n"
            "Cancel keeps you on Dosage Prediction."
        )
        resume = box.addButton("Resume session", QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton("Discard and load", QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(resume)
        box.setEscapeButton(cancel)
        try:
            box.exec()
            if box.clickedButton() is discard:
                return "discard"
            if box.clickedButton() is resume:
                return "resume"
            return "cancel"
        finally:
            box.deleteLater()

    def _handle_validate_dosage(self, prediction_data: dict) -> None:
        page = self.dosage_recommendation
        if not isinstance(prediction_data, dict):
            page.show_notice("A completed prediction is required.")
            return
        role = prediction_data.get("selected_for_validation")
        try:
            payload = deepcopy(prediction_data)
            payload["recommendation"] = self.prediction_service.validation_target(payload, role)
            settings = self.settings.settings_service.get_active_configuration()
            if (
                not settings or settings.get("id") != payload.get("settings_id")
                or not isinstance(settings.get("name"), str) or not settings["name"].strip()
                or not isinstance(settings.get("coagulation_config"), dict)
            ):
                raise ValueError("Review the active Treatment settings first.")
            procedure = {k: deepcopy(settings[k]) for k in ("id", "name", "coagulation_config")}

            def resolve(current_ref, next_ref, trials):
                decision = self._choose_treatment_session(current_ref, next_ref, trials)
                if decision == "discard":
                    # Settings can finish saving while a modal runs its Qt event loop.
                    self.prediction_service.validation_target(payload, role)
                return decision

            show_treatment = self.treatment.load_validation_data(
                payload, procedure=procedure, resolve_conflict=resolve
            )
        except ValueError as exc:
            page.show_notice(str(exc))
            return
        page.show_notice()
        if show_treatment:
            self._navigate_to(self.treatment)
            
    def _refresh_treatment_records(self, _saved_record: dict) -> None:
        records = self.treatment.treatment_service.list_records()
        self.history.set_records(records)
        self.dashboard.set_data(records)
