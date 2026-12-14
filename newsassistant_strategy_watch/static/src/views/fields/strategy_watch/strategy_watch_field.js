/** @odoo-module **/

import { BooleanFavoriteField } from "@web/views/fields/boolean_favorite/boolean_favorite_field";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

export class StrategyWatchField extends BooleanFavoriteField {
    get label() {
        return this.props.record.data[this.props.name]
            ? _t("Remove from Strategy Watch")
            : _t("Add to Strategy Watch");
    }
}

// Odoo 16 registers field components as classes (with statics), not descriptor
// objects, and its boolean_favorite template hardcodes the "Favorites" wording,
// so use a dedicated template that renders the strategy-specific label.
StrategyWatchField.template = "newsassistant_strategy_watch.StrategyWatchField";
StrategyWatchField.displayName = _t("Strategy Watch");
StrategyWatchField.supportedTypes = ["boolean"];
StrategyWatchField.isEmpty = () => false;
StrategyWatchField.extractProps = ({ attrs }) => ({
    noLabel: Boolean(attrs.nolabel),
});

registry.category("fields").add("strategy_watch", StrategyWatchField);
