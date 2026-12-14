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

// Odoo 16's boolean_favorite template hardcodes "Add/Remove from Favorites",
// and its extractProps receives no dynamicInfo argument, so use a dedicated
// template that renders the strategy-specific label.
StrategyWatchField.template = "newsassistant_strategy_watch.StrategyWatchField";

export const strategyWatchField = {
    component: StrategyWatchField,
    displayName: _t("Strategy Watch"),
    supportedTypes: ["boolean"],
    isEmpty: () => false,
    extractProps: ({ attrs }) => ({
        noLabel: Boolean(attrs.nolabel),
    }),
};

registry.category("fields").add("strategy_watch", strategyWatchField);
