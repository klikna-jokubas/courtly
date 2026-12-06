from django.shortcuts import render

from .forms import RecommendationForm
from .services import RecommendationError, recommend


def recommendations(request):
    form = RecommendationForm(request.GET or None)
    results = None
    error = None

    # FR-28: an invalid form is never sent to the DI component.
    if form.is_bound and form.is_valid():
        try:
            results = recommend(form.cleaned_data, request.user)
        except RecommendationError:
            error = "We could not get recommendations right now. Please try again."

    return render(request, "recommendations/recommendations.html", {
        "form": form,
        "results": results,
        "error": error,
    })
