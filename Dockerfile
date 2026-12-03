FROM condaforge/miniforge3

RUN conda config --add channels bioconda nodefaults && \
    conda config --add channels conda-forge nodefaults && \
    conda install python>=3.14.10 taxonkit

ADD . /app
WORKDIR /app
RUN pip install .

CMD ["classify run-reclassification"]
