from commerce_studio_360.www.commerce_account import build_context

no_cache = 1


def get_context(context):
	return build_context(context, True)
