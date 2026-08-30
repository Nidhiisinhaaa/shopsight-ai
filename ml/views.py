from django.shortcuts import render

from analytics import services


def insights(request):
    options = services.filter_options()
    return render(
        request,
        "ml/insights.html",
        {
            "state_options": options["states"],
            "category_options": options["categories"],
        },
    )
