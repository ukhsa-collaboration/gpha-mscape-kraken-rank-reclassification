FROM anaconda/miniconda:latest

RUN conda config --add channels bioconda conda-forge nodefaults && \
    conda install python>=3.14.10 taxonkit

ADD . /app
WORKDIR /app
RUN pip install .

CMD ["classify run-reclassification"]
